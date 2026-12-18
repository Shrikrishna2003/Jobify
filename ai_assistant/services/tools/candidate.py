import re
from functools import reduce
from operator import or_

from django.db.models import Q
from django.urls import reverse
from django.utils import timezone

from delivery.arbeitnow import ArbeitNowAPIError, fetch_arbeitnow_jobs
from delivery.models import AppliedJob, JobNotification

from ..matching import describe_match, load_candidate_profile, score_job
from ..resume_parser import get_resume_text
from ..skills import canonical, split_skills
from .base import (
    Tool, ToolError, ToolResult, bool_arg, clip, int_arg, list_arg, str_arg,
)

STOPWORDS = {
    'a', 'an', 'the', 'and', 'or', 'in', 'at', 'for', 'of', 'to', 'with', 'me', 'my',
    'i', 'find', 'show', 'get', 'search', 'looking', 'look', 'want', 'need', 'jobs',
    'job', 'role', 'roles', 'position', 'positions', 'opening', 'openings', 'vacancy',
    'vacancies', 'opportunity', 'opportunities', 'near', 'any', 'some', 'please',
}

LOCATION_ALIASES = {
    'bengaluru': ['bangalore'], 'bangalore': ['bengaluru'],
    'gurugram': ['gurgaon'], 'gurgaon': ['gurugram'],
    'mumbai': ['bombay'], 'chennai': ['madras'], 'kolkata': ['calcutta'],
}

STATUS_MEANING = {
    'Submitted': 'The application was received and is waiting for the recruiter to review it.',
    'Shortlisted': 'The recruiter picked this application to move forward. Expect contact by email or phone about next steps.',
    'Rejected': 'The recruiter decided not to move forward with this application for this role.',
}


# ---------- shared helpers ----------

def active_jobs():
    today = timezone.localdate()
    return JobNotification.objects.filter(job_status='Active').filter(
        Q(application_deadline__isnull=True) | Q(application_deadline__gte=today)
    )


def _tokens(text, min_len=2):
    found = re.findall(r'[a-z0-9+#.]+', (text or '').lower())
    tokens = []
    for token in found:
        token = token.strip('.') if not token.startswith('.') else token
        if len(token) >= min_len and token not in STOPWORDS and token not in tokens:
            tokens.append(token)
    return tokens[:6]


def normalize_employment_type(text):
    lowered = (text or '').lower()
    if 'intern' in lowered:
        return 'Internship'
    if 'part' in lowered:
        return 'Part-Time'
    if 'full' in lowered:
        return 'Full-Time'
    return ''


def _applied_ids(ctx):
    return set(AppliedJob.objects.filter(customer=ctx.customer).values_list('job_id', flat=True))


def _username(ctx):
    return ctx.user.get_username()


def job_summary(job, applied_ids=()):
    return {
        'job_id': job.id,
        'title': job.job_title,
        'company': job.company_name,
        'location': job.job_location,
        'employment_type': job.employment_type,
        'experience_required': job.experience_required,
        'salary': job.salary_package,
        'required_skills': split_skills(job.required_skills),
        'deadline': job.application_deadline.isoformat() if job.application_deadline else None,
        'accepting_applications': job.accepts_applications,
        'already_applied': job.id in applied_ids,
    }


def job_card(ctx, job, applied=False, match=None):
    username = _username(ctx)
    links = [{'label': 'View details', 'url': reverse('job_details', args=[job.id, username])}]
    if job.accepts_applications and not applied:
        links.append({'label': 'Apply', 'url': reverse('apply_job', args=[job.id, username])})
    card = {
        'title': job.job_title,
        'subtitle': job.company_name,
        'meta': [v for v in (job.employment_type, job.job_location, job.salary_package) if v],
        'links': links,
    }
    if applied:
        card['badge'] = 'Applied'
    if match is not None and match.score is not None:
        card['score'] = match.score
        card['score_label'] = 'Skill match'
        card['chips'] = (
            [{'text': s, 'kind': 'match'} for s in match.matched[:8]]
            + [{'text': s, 'kind': 'gap'} for s in match.missing[:8]]
        )
    else:
        card['chips'] = [{'text': s, 'kind': 'skill'} for s in split_skills(job.required_skills)[:6]]
    return card


def _get_job(job_id):
    try:
        return JobNotification.objects.get(pk=int(job_id))
    except (TypeError, ValueError, JobNotification.DoesNotExist):
        raise ToolError('No job with that id exists.')


# ---------- search_jobs ----------

def _location_filter(location):
    terms = []
    for token in _tokens(location):
        terms.append(token)
        terms.extend(LOCATION_ALIASES.get(token, []))
    if not terms:
        return None
    return reduce(or_, [Q(job_location__icontains=t) for t in terms])


def _rank(job, terms):
    """(terms matched, weighted score) for ordering results."""
    matched, weight = 0, 0.0
    title, role = job.job_title.lower(), job.job_role.lower()
    company, skills = job.company_name.lower(), job.required_skills.lower()
    desc = job.job_description.lower()
    for term in terms:
        hit = False
        for text, w in ((title, 3), (role, 2), (skills, 2), (company, 1), (desc, 0.5)):
            if term in text:
                weight += w
                hit = True
        matched += hit
    return matched, weight


def _external_matches(terms, location, remote, limit):
    try:
        jobs = fetch_arbeitnow_jobs()
    except ArbeitNowAPIError as error:
        jobs = error.stale_jobs or []
    except Exception:
        jobs = []
    location_terms = _tokens(location)
    results = []
    for job in jobs:
        text = ' '.join([job['title'], job['company_name'], job['description'], *job['tags']]).lower()
        if terms and not all(term in text for term in terms):
            continue
        if location_terms and not any(t in job['location'].lower() for t in location_terms):
            continue
        if remote and not (job.get('remote') or 'remote' in job['location'].lower()):
            continue
        results.append(job)
        if len(results) >= limit:
            break
    return results


def search_jobs(ctx, args):
    keywords = _tokens(str_arg(args, 'keywords', 200))
    skills = [canonical(s) for s in list_arg(args, 'skills', 6)]
    location = str_arg(args, 'location', 100)
    remote = bool_arg(args, 'remote')
    if re.search(r'(?i)\bremote\b', location):
        remote = True
        location = re.sub(r'(?i)\bremote\b', '', location).strip(' ,')
    employment_type = normalize_employment_type(str_arg(args, 'employment_type', 30))
    limit = int_arg(args, 'limit', 6, 1, 10)
    include_external = bool_arg(args, 'include_external', True)

    queryset = active_jobs()
    if employment_type:
        queryset = queryset.filter(employment_type=employment_type)
    location_filter = _location_filter(location)
    if location_filter is not None:
        queryset = queryset.filter(location_filter)
    if remote:
        queryset = queryset.filter(
            Q(job_location__icontains='remote')
            | Q(job_title__icontains='remote')
            | Q(job_description__icontains='remote')
        )
    terms = keywords + [s for s in skills if s not in keywords]
    if terms:
        condition = Q()
        for term in terms:
            condition |= (
                Q(job_title__icontains=term) | Q(job_role__icontains=term)
                | Q(company_name__icontains=term) | Q(required_skills__icontains=term)
                | Q(job_description__icontains=term)
            )
        queryset = queryset.filter(condition)

    ranked = sorted(
        ((_rank(job, terms), job) for job in queryset.order_by('-posted_date', '-pk')[:200]),
        key=lambda item: (-item[0][0], -item[0][1], -item[1].pk),
    )
    partial = False
    if terms and ranked:
        full = [item for item in ranked if item[0][0] == len(terms)]
        if full:
            ranked = full
        else:
            partial = True
    found = [job for _, job in ranked[:limit]]

    applied = _applied_ids(ctx)
    cards = [job_card(ctx, job, job.id in applied) for job in found]
    data = {
        'total_found': len(ranked),
        'showing': len(found),
        'partial_match': partial,
        'jobs': [job_summary(job, applied) for job in found],
    }

    if include_external and len(found) < 3:
        external = _external_matches(terms, location, remote, 4)
        data['external_jobs'] = [
            {'title': j['title'], 'company': j['company_name'], 'location': j['location']}
            for j in external
        ]
        for job in external:
            cards.append({
                'title': job['title'],
                'subtitle': job['company_name'],
                'meta': [job['location']],
                'badge': 'External listing',
                'chips': [{'text': t, 'kind': 'skill'} for t in job['tags'][:5]],
                'links': [{'label': 'View on Arbeitnow', 'url': job['url']}],
            })
    if not found and not data.get('external_jobs'):
        data['note'] = (
            'No active Jobify listings match. Suggest broadening the location, '
            'skills or employment type.'
        )
    return ToolResult(data, cards)


# ---------- job details, applications, profile ----------

def get_job_details(ctx, args):
    job = _get_job(args.get('job_id'))
    applied = job.id in _applied_ids(ctx)
    data = job_summary(job, {job.id} if applied else ())
    data.update({
        'job_role': job.job_role,
        'number_of_openings': job.number_of_openings,
        'description': clip(job.job_description, 2500),
    })
    return ToolResult(data, [job_card(ctx, job, applied)])


def get_my_applications(ctx, args):
    status = str_arg(args, 'status', 20).title()
    queryset = AppliedJob.objects.filter(customer=ctx.customer).select_related('job')
    if status in STATUS_MEANING:
        queryset = queryset.filter(status=status)
    applications = list(queryset.order_by('-applied_at')[:15])
    username = _username(ctx)
    items, cards = [], []
    for application in applications:
        job = application.job
        items.append({
            'job_title': job.job_title,
            'company': job.company_name,
            'status': application.status,
            'what_it_means': STATUS_MEANING.get(application.status, ''),
            'applied_on': application.applied_at.date().isoformat(),
            'job_still_open': job.accepts_applications,
        })
        cards.append({
            'title': job.job_title,
            'subtitle': job.company_name,
            'meta': [f'Applied {application.applied_at:%d %b %Y}'],
            'badge': application.status,
            'links': [{'label': 'All my applications', 'url': reverse('application_history', args=[username])}],
        })
    data = {'total': len(items), 'applications': items}
    if not items:
        data['note'] = 'The candidate has no applications' + (f' with status {status}.' if status in STATUS_MEANING else ' yet.')
    return ToolResult(data, cards)


def get_my_profile(ctx, args):
    customer = ctx.customer
    profile = load_candidate_profile(customer)
    resume_excerpt = clip(get_resume_text(customer.resume), 2000) if customer.resume else ''
    return ToolResult({
        'professional_title': customer.professional_title,
        'summary': clip(customer.professional_summary, 800),
        'skills': split_skills(customer.skills),
        'experience': clip(customer.experience, 1500),
        'portfolio_url': customer.portfolio_url,
        'has_resume': profile.has_resume,
        'resume_excerpt': resume_excerpt,
        'profile_is_empty': not profile.has_any_data,
    })


# ---------- matching ----------

def _profile_gap_result(ctx):
    return ToolResult({
        'error': 'The candidate profile has no skills, experience or readable resume yet. '
                 'Ask them to complete their profile or upload a PDF/DOCX resume.',
    }, [{
        'title': 'Complete your profile',
        'subtitle': 'Add skills and upload a resume to get match scores.',
        'links': [{'label': 'Open my profile', 'url': reverse('candidate_profile', args=[_username(ctx)])}],
    }])


def match_me_to_job(ctx, args):
    job = _get_job(args.get('job_id'))
    profile = load_candidate_profile(ctx.customer)
    if not profile.has_any_data:
        return _profile_gap_result(ctx)
    result = score_job(profile, job)
    data = result.to_dict()
    data.update({
        'job_title': job.job_title,
        'company': job.company_name,
        'experience_required': job.experience_required,
        'candidate_experience': clip(ctx.customer.experience, 500),
        'resume_was_read': profile.resume_text_found,
        'how_score_works': 'Share of the job\'s required skills found in the profile and resume. Skills only; experience is not scored.',
        'summary': describe_match(result),
    })
    applied = job.id in _applied_ids(ctx)
    return ToolResult(data, [job_card(ctx, job, applied, match=result)])


def recommend_jobs(ctx, args):
    limit = int_arg(args, 'limit', 5, 1, 8)
    profile = load_candidate_profile(ctx.customer)
    if not profile.has_any_data:
        return _profile_gap_result(ctx)
    applied = _applied_ids(ctx)
    scored = []
    for job in active_jobs().exclude(pk__in=applied).order_by('-posted_date', '-pk')[:300]:
        result = score_job(profile, job)
        if result.score:
            scored.append((result.score, job.pk, job, result))
    scored.sort(key=lambda item: (-item[0], -item[1]))
    top = scored[:limit]
    data = {
        'resume_was_read': profile.resume_text_found,
        'recommendations': [
            {**job_summary(job), 'match': result.to_dict()} for _, _, job, result in top
        ],
    }
    if not top:
        data['note'] = 'No open jobs share skills with this profile yet. Suggest adding skills or searching by keyword.'
    return ToolResult(data, [job_card(ctx, job, False, match=result) for _, _, job, result in top])


# ---------- registry ----------

CANDIDATE = ('candidate',)
S, N, B = 'STRING', 'INTEGER', 'BOOLEAN'

TOOLS = [
    Tool(
        name='search_jobs',
        description=(
            'Search active Jobify job listings. Convert the user request into filters. '
            'Returns real jobs from the database (and a few external listings if few match).'
        ),
        properties={
            'keywords': {'type': S, 'description': 'Job title or role words, e.g. "python developer". Leave out location and employment type.'},
            'skills': {'type': 'ARRAY', 'items': {'type': S}, 'description': 'Specific skills, e.g. ["python", "django"].'},
            'location': {'type': S, 'description': 'City or region, e.g. "Bengaluru".'},
            'remote': {'type': B, 'description': 'True if the user wants remote work.'},
            'employment_type': {'type': S, 'description': 'One of Full-Time, Part-Time, Internship.'},
            'limit': {'type': N, 'description': 'Max jobs to show, 1-10. Default 6.'},
        },
        roles=CANDIDATE,
        func=search_jobs,
    ),
    Tool(
        name='get_job_details',
        description='Get full details of one job by its job_id.',
        properties={'job_id': {'type': N, 'description': 'The job_id from a search result.'}},
        required=('job_id',),
        roles=CANDIDATE,
        func=get_job_details,
    ),
    Tool(
        name='get_my_applications',
        description="List the signed-in candidate's own applications with status and a plain-language meaning of each status.",
        properties={'status': {'type': S, 'description': 'Optional filter: Submitted, Shortlisted or Rejected.'}},
        roles=CANDIDATE,
        func=get_my_applications,
    ),
    Tool(
        name='get_my_profile',
        description="Get the candidate's own profile: title, summary, skills, experience and a resume excerpt. Use for cover letters, interview prep and career roadmaps.",
        properties={},
        roles=CANDIDATE,
        func=get_my_profile,
    ),
    Tool(
        name='match_me_to_job',
        description="Compare the candidate's profile and resume with one job. Returns a skill-match score with matched and missing skills.",
        properties={'job_id': {'type': N, 'description': 'The job_id to compare against.'}},
        required=('job_id',),
        roles=CANDIDATE,
        func=match_me_to_job,
    ),
    Tool(
        name='recommend_jobs',
        description='Recommend open jobs that best match the candidate profile and resume, with match scores.',
        properties={'limit': {'type': N, 'description': 'How many jobs, 1-8. Default 5.'}},
        roles=CANDIDATE,
        func=recommend_jobs,
    ),
]
