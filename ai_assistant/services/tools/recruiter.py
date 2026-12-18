from collections import Counter
from datetime import timedelta

from django.db.models import Count
from django.urls import reverse
from django.utils import timezone

from delivery.models import AppliedJob, Customer, JobNotification

from ..matching import describe_match, load_candidate_profile, score_job
from ..skills import split_skills
from .base import Tool, ToolError, ToolResult, clip, int_arg, list_arg, str_arg, text_arg
from ...models import ApplicationAnalysis

MAX_ANALYSED = 30
RECRUITER = ('recruiter',)


def managed_jobs(ctx):
    """Jobs this user may manage. Same rule as delivery.views._managed_jobs."""
    jobs = JobNotification.objects.all().order_by('-posted_date', '-pk')
    if ctx.user.is_staff:
        return jobs
    if ctx.customer is None or ctx.customer.role != Customer.RECRUITER:
        return jobs.none()
    return jobs.filter(posted_by=ctx.customer)


def _own_job(ctx, job_id):
    try:
        return managed_jobs(ctx).get(pk=int(job_id))
    except (TypeError, ValueError, JobNotification.DoesNotExist):
        raise ToolError('No job with that id was found among your postings.')


# ---------- list_my_jobs ----------

def list_my_jobs(ctx, args):
    jobs = managed_jobs(ctx).annotate(n=Count('appliedjob'))[:25]
    items = [{
        'job_id': job.id,
        'title': job.job_title,
        'company': job.company_name,
        'status': job.effective_status,
        'applications': job.n,
        'posted_on': job.posted_date.date().isoformat(),
    } for job in jobs]
    data = {'jobs': items}
    if not items:
        data['note'] = 'No jobs posted yet. Offer to draft one.'
    return ToolResult(data)


# ---------- draft_job_posting ----------

def _model_field_limit(name):
    return JobNotification._meta.get_field(name).max_length


def draft_job_posting(ctx, args):
    employment = str_arg(args, 'employment_type', 30)
    valid_types = {value for value, _ in JobNotification.EMPLOYMENT_TYPES}
    employment = employment if employment in valid_types else 'Full-Time'
    skills = ', '.join(list_arg(args, 'required_skills', 15))
    company = str_arg(args, 'company_name', 200)
    if not company and ctx.customer is not None:
        company = ctx.customer.company_legal_name

    try:
        openings = max(1, int(args.get('number_of_openings', 1)))
    except (TypeError, ValueError):
        openings = 1

    draft = {
        'job_title': str_arg(args, 'job_title', _model_field_limit('job_title')),
        'company_name': company[:_model_field_limit('company_name')],
        'job_role': str_arg(args, 'job_role', _model_field_limit('job_role')),
        'job_description': text_arg(args, 'job_description', 6000),
        'required_skills': skills[:_model_field_limit('required_skills')],
        'experience_required': str_arg(args, 'experience_required', _model_field_limit('experience_required')),
        'job_location': str_arg(args, 'job_location', _model_field_limit('job_location')),
        'employment_type': employment,
        'salary_package': str_arg(args, 'salary_package', _model_field_limit('salary_package')),
        'number_of_openings': openings,
    }
    if not draft['job_title'] or not draft['job_description']:
        raise ToolError('A job title and a written job description are required to create a draft.')

    if ctx.session is not None:
        ctx.session['ai_job_draft'] = draft
    missing = [
        label for key, label in (
            ('company_name', 'company name'), ('job_location', 'location'),
            ('salary_package', 'salary'), ('experience_required', 'experience'),
        ) if not draft[key]
    ]
    card = {
        'title': draft['job_title'],
        'subtitle': draft['company_name'] or 'Company not set',
        'meta': [v for v in (draft['employment_type'], draft['job_location'], draft['experience_required']) if v],
        'chips': [{'text': s, 'kind': 'skill'} for s in split_skills(draft['required_skills'])[:8]],
        'body': clip(draft['job_description'], 700),
        'links': [{'label': 'Review in Post Job form', 'url': reverse('open_add_job') + '?ai_draft=1'}],
        'badge': 'Draft',
    }
    return ToolResult({
        'draft_saved': True,
        'fields_still_empty': missing,
        'next_step': 'The recruiter must open the Post Job form, review every field, and submit it. Nothing is posted yet.',
    }, [card])


# ---------- analyze_applicants ----------

def analyze_applicants(ctx, args):
    job = _own_job(ctx, args.get('job_id'))
    required = split_skills(job.required_skills)
    applications = list(
        AppliedJob.objects.filter(job=job)
        .select_related('customer__user')
        .order_by('-applied_at')[:MAX_ANALYSED]
    )
    total = AppliedJob.objects.filter(job=job).count()
    if not required:
        return ToolResult({
            'job_title': job.job_title,
            'error': 'This job lists no required skills, so applicants cannot be scored. Suggest adding required skills to the job.',
        })

    rows = []
    for application in applications:
        customer = application.customer
        profile = load_candidate_profile(customer, application.resume or None)
        result = score_job(profile, job)
        summary = describe_match(result)
        ApplicationAnalysis.objects.update_or_create(
            application=application,
            defaults={
                'match_score': result.score,
                'matched_skills': result.matched,
                'missing_skills': result.missing,
                'summary': summary,
                'resume_used': profile.resume_text_found,
            },
        )
        rows.append((result, application, customer, profile))
    rows.sort(key=lambda row: (-(row[0].score or 0), -row[1].pk))

    candidates, cards = [], []
    for result, application, customer, profile in rows:
        candidates.append({
            'application_id': application.id,
            'candidate': customer.username,
            'headline': customer.professional_title,
            'score': result.score,
            'matched_skills': result.matched,
            'missing_skills': result.missing,
            'experience_note': clip(customer.experience, 300),
            'resume_text_read': profile.resume_text_found,
            'status': application.status,
        })
    for result, application, customer, profile in rows[:10]:
        links = [{'label': 'Open applicants', 'url': reverse('recruiter_applications', args=[job.id])}]
        if application.resume:
            links.append({'label': 'Resume', 'url': reverse('resume_download', args=[application.id])})
        cards.append({
            'title': customer.username,
            'subtitle': customer.professional_title or 'No title on profile',
            'meta': [f'Applied {application.applied_at:%d %b}', application.status],
            'score': result.score,
            'score_label': 'Skill match',
            'chips': (
                [{'text': s, 'kind': 'match'} for s in result.matched[:8]]
                + [{'text': s, 'kind': 'gap'} for s in result.missing[:8]]
            ),
            'links': links,
        })
    return ToolResult({
        'job_title': job.job_title,
        'required_skills': required,
        'total_applicants': total,
        'analysed': len(candidates),
        'ranked_candidates': candidates,
        'reminder': 'Scores are skill overlap only. The recruiter makes every hiring decision.',
    }, cards)


# ---------- hiring_stats ----------

def hiring_stats(ctx, args):
    days = int_arg(args, 'days', 7, 1, 365)
    jobs = managed_jobs(ctx)
    title = 'All your jobs'
    if args.get('job_id') not in (None, ''):
        job = _own_job(ctx, args.get('job_id'))
        jobs = jobs.filter(pk=job.pk)
        title = job.job_title

    applications = AppliedJob.objects.filter(job__in=jobs)
    since = timezone.now() - timedelta(days=days)
    by_status = dict(applications.values_list('status').annotate(n=Count('id')))
    per_job = list(
        jobs.annotate(n=Count('appliedjob')).filter(n__gt=0).order_by('-n')[:5]
        .values_list('job_title', 'n')
    )
    job_list = list(jobs[:500])
    required_counter = Counter(s for job in job_list for s in split_skills(job.required_skills))
    candidate_counter = Counter()
    applicant_ids = set(applications.values_list('customer_id', flat=True))
    for skills in Customer.objects.filter(pk__in=applicant_ids).values_list('skills', flat=True):
        candidate_counter.update(set(split_skills(skills)))

    data = {
        'scope': title,
        'window_days': days,
        'jobs_total': len(job_list),
        'jobs_open_now': sum(1 for job in job_list if job.accepts_applications),
        'applications_total': applications.count(),
        'applications_in_window': applications.filter(applied_at__gte=since).count(),
        'applications_by_status': {k: by_status.get(k, 0) for k in ('Submitted', 'Shortlisted', 'Rejected')},
        'most_applied_jobs': [{'title': t, 'applications': n} for t, n in per_job],
        'jobs_without_applications': jobs.annotate(n=Count('appliedjob')).filter(n=0).count(),
        'top_required_skills': required_counter.most_common(8),
        'top_applicant_skills': candidate_counter.most_common(8),
    }
    card = {
        'title': f'Hiring snapshot: {title}',
        'subtitle': f'Last {days} day{"s" if days != 1 else ""}',
        'meta': [
            f'{data["applications_in_window"]} new applications',
            f'{data["applications_total"]} in total',
            f'{data["jobs_open_now"]} open jobs',
        ],
        'chips': [
            {'text': f'{k}: {v}', 'kind': 'skill'} for k, v in data['applications_by_status'].items()
        ],
        'links': [{'label': 'My jobs', 'url': reverse('show_job')}],
    }
    return ToolResult(data, [card])


# ---------- registry ----------

S, N = 'STRING', 'INTEGER'

TOOLS = [
    Tool(
        name='list_my_jobs',
        description="List the recruiter's job postings with job_id, status and application counts. Use it to find the job_id when the recruiter names a job.",
        properties={},
        roles=RECRUITER,
        func=list_my_jobs,
    ),
    Tool(
        name='draft_job_posting',
        description=(
            'Save a drafted job posting that opens pre-filled in the Post Job form. '
            'YOU write the full job_description (summary, responsibilities, qualifications, nice-to-haves). '
            'Nothing is posted until the recruiter submits the form.'
        ),
        properties={
            'job_title': {'type': S},
            'job_role': {'type': S, 'description': 'Short role label, e.g. "Backend Developer".'},
            'company_name': {'type': S, 'description': 'Only if the recruiter gave it.'},
            'job_description': {'type': S, 'description': 'The complete written description.'},
            'required_skills': {'type': 'ARRAY', 'items': {'type': S}},
            'experience_required': {'type': S, 'description': 'e.g. "2-4 years" or "Fresher".'},
            'job_location': {'type': S},
            'employment_type': {'type': S, 'description': 'Full-Time, Part-Time or Internship.'},
            'salary_package': {'type': S, 'description': 'Only if given; otherwise leave empty.'},
            'number_of_openings': {'type': N},
        },
        required=('job_title', 'job_description'),
        roles=RECRUITER,
        func=draft_job_posting,
    ),
    Tool(
        name='analyze_applicants',
        description=(
            "Score and rank the applicants of one of the recruiter's jobs by skill match "
            'against the job requirements, using each applicant profile and submitted resume.'
        ),
        properties={'job_id': {'type': N, 'description': 'The job to analyse.'}},
        required=('job_id',),
        roles=RECRUITER,
        func=analyze_applicants,
    ),
    Tool(
        name='hiring_stats',
        description='Application and hiring numbers for the recruiter: counts, statuses, busiest jobs and common skills.',
        properties={
            'days': {'type': N, 'description': 'Time window in days for "new applications". Default 7.'},
            'job_id': {'type': N, 'description': 'Optional: limit to one job.'},
        },
        roles=RECRUITER,
        func=hiring_stats,
    ),
]
