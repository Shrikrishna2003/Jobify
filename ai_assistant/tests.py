import io
import json
from datetime import timedelta
from tempfile import TemporaryDirectory
from unittest.mock import patch

from django.contrib.auth import get_user_model
from django.core.cache import cache
from django.core.files.base import ContentFile
from django.test import Client, TestCase, override_settings
from django.urls import reverse
from django.utils import timezone

from delivery.arbeitnow import ArbeitNowAPIError
from delivery.models import AppliedJob, Customer, JobNotification

from .models import ApplicationAnalysis, ChatMessage, ChatSession
from .services import llm
from .services.llm import FunctionCall, LLMResponse
from .services.matching import load_candidate_profile, score_job
from .services.resume_parser import extract_text_from_bytes
from .services.skills import split_skills, term_in_text
from .services.tools import ALL_TOOLS, declarations_for, execute
from .services.tools.base import ToolContext

User = get_user_model()


# ---------- helpers ----------

def make_user(username, role=Customer.CANDIDATE, staff=False, **profile):
    user = User.objects.create_user(
        username=username, email=f'{username}@example.com', password='pw', is_staff=staff,
    )
    customer = Customer.objects.create(
        user=user, mobile='9999999999', address='Somewhere', role=role, **profile,
    )
    return user, customer


def make_job(title='Python Developer', skills='Python, Django, SQL', recruiter=None, **extra):
    fields = dict(
        job_title=title, company_name='Acme', job_description='Build things.',
        job_role='Developer', required_skills=skills, experience_required='2 years',
        job_location='Bengaluru', employment_type='Full-Time', salary_package='10 LPA',
        posted_by=recruiter,
    )
    fields.update(extra)
    return JobNotification.objects.create(**fields)


def make_docx(text):
    from docx import Document

    document = Document()
    document.add_paragraph(text)
    buffer = io.BytesIO()
    document.save(buffer)
    return buffer.getvalue()


def make_pdf(text):
    """A minimal one-page PDF whose text pypdf can extract."""
    stream = f'BT /F1 12 Tf 72 720 Td ({text}) Tj ET'.encode()
    objects = [
        b'<< /Type /Catalog /Pages 2 0 R >>',
        b'<< /Type /Pages /Kids [3 0 R] /Count 1 >>',
        b'<< /Type /Page /Parent 2 0 R /MediaBox [0 0 612 792] /Contents 4 0 R '
        b'/Resources << /Font << /F1 5 0 R >> >> >>',
        b'<< /Length %d >>\nstream\n' % len(stream) + stream + b'\nendstream',
        b'<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>',
    ]
    out, offsets = b'%PDF-1.4\n', []
    for number, body in enumerate(objects, start=1):
        offsets.append(len(out))
        out += b'%d 0 obj\n' % number + body + b'\nendobj\n'
    xref = len(out)
    out += b'xref\n0 %d\n0000000000 65535 f \n' % (len(objects) + 1)
    for offset in offsets:
        out += b'%010d 00000 n \n' % offset
    out += b'trailer\n<< /Size %d /Root 1 0 R >>\nstartxref\n%d\n%%%%EOF' % (len(objects) + 1, xref)
    return out


class ScriptedClient:
    """Stands in for the LLM: returns scripted responses and records what it was sent."""

    def __init__(self, *steps):
        self.steps = list(steps)
        self.calls = []

    def generate(self, system, contents, tools=None):
        self.calls.append({'system': system, 'contents': list(contents), 'tools': tools})
        return self.steps.pop(0)


def say(text):
    return LLMResponse(text=text)


def call(name, **args):
    return LLMResponse(function_calls=[FunctionCall(name=name, args=args, id=f'id-{name}')])


def ctx_for(user, customer, role, session=None):
    return ToolContext(user=user, customer=customer, role=role, session=session)


# ---------- skills & parsing ----------

class SkillTests(TestCase):
    def test_split_normalises_and_dedupes(self):
        self.assertEqual(
            split_skills('Python, py; Django | REST API\nNodeJS, python'),
            ['python', 'django', 'rest', 'node.js'],
        )

    def test_term_matching_whole_terms_and_aliases(self):
        self.assertTrue(term_in_text('c++', 'worked with c++ and rust'))
        self.assertTrue(term_in_text('node.js', 'built apis in nodejs'))
        self.assertTrue(term_in_text('postgresql', 'experienced with postgres'))
        self.assertFalse(term_in_text('java', 'strong javascript skills'))
        self.assertFalse(term_in_text('sql', 'nosql databases'))

    def test_ambiguous_short_skills_not_matched_in_free_text(self):
        self.assertFalse(term_in_text('go', 'ready to go the extra mile'))
        self.assertFalse(term_in_text('r', 'r&d experience'))


class ResumeParserTests(TestCase):
    def test_docx_text(self):
        self.assertIn('django', extract_text_from_bytes(make_docx('Senior Django developer')).lower())

    def test_pdf_text(self):
        self.assertIn('kubernetes', extract_text_from_bytes(make_pdf('Kubernetes and Docker')).lower())

    def test_garbage_returns_empty(self):
        with self.assertLogs('ai_assistant.services.resume_parser', level='WARNING'):
            self.assertEqual(extract_text_from_bytes(b'%PDF-1.4 not really a pdf'), '')
        self.assertEqual(extract_text_from_bytes(b'hello'), '')


# ---------- access control & endpoints ----------

@override_settings(GEMINI_API_KEY='test-key', AI_MAX_REQUESTS_PER_HOUR=100)
class EndpointTests(TestCase):
    def setUp(self):
        cache.clear()
        self.user, self.customer = make_user('asha')

    def post(self, client, payload):
        return client.post(reverse('ai_chat'), json.dumps(payload), content_type='application/json')

    def test_anonymous_gets_401(self):
        client = Client()
        self.assertEqual(client.get(reverse('ai_history')).status_code, 401)
        self.assertEqual(self.post(client, {'message': 'hi'}).status_code, 401)

    def test_pending_recruiter_gets_403(self):
        user, _ = make_user('pending', role=Customer.RECRUITER_PENDING)
        self.client.force_login(user)
        self.assertEqual(self.client.get(reverse('ai_history')).status_code, 403)
        self.assertEqual(self.post(self.client, {'message': 'hi'}).status_code, 403)

    def test_candidate_history_has_role_and_suggestions(self):
        self.client.force_login(self.user)
        data = self.client.get(reverse('ai_history')).json()
        self.assertEqual(data['role'], 'candidate')
        self.assertTrue(data['suggestions'])
        self.assertTrue(data['configured'])

    def test_recruiter_and_staff_get_recruiter_role(self):
        recruiter, _ = make_user('rec', role=Customer.RECRUITER)
        staff, _ = make_user('boss', staff=True)
        for user in (recruiter, staff):
            self.client.force_login(user)
            self.assertEqual(self.client.get(reverse('ai_history')).json()['role'], 'recruiter')

    def test_chat_rejects_get(self):
        self.client.force_login(self.user)
        self.assertEqual(self.client.get(reverse('ai_chat')).status_code, 405)

    def test_chat_enforces_csrf(self):
        client = Client(enforce_csrf_checks=True)
        client.force_login(self.user)
        self.assertEqual(self.post(client, {'message': 'hi'}).status_code, 403)

    def test_bad_messages(self):
        self.client.force_login(self.user)
        self.assertEqual(self.post(self.client, {'message': '  '}).status_code, 400)
        self.assertEqual(self.post(self.client, {'message': 123}).status_code, 400)
        self.assertEqual(self.post(self.client, {'message': 'x' * 1501}).status_code, 400)
        self.assertEqual(
            self.client.post(reverse('ai_chat'), 'not json', content_type='application/json').status_code, 400,
        )

    @override_settings(GEMINI_API_KEY='')
    def test_not_configured_gives_503(self):
        self.client.force_login(self.user)
        response = self.post(self.client, {'message': 'hi'})
        self.assertEqual(response.status_code, 503)
        self.assertIn('GEMINI_API_KEY', response.json()['error'])
        self.assertFalse(self.client.get(reverse('ai_history')).json()['configured'])

    @override_settings(AI_MAX_REQUESTS_PER_HOUR=2)
    def test_rate_limit(self):
        self.client.force_login(self.user)
        fake = ScriptedClient(say('a'), say('b'), say('c'))
        with patch('ai_assistant.services.llm.get_client', return_value=fake):
            codes = [self.post(self.client, {'message': 'hi'}).status_code for _ in range(3)]
        self.assertEqual(codes, [200, 200, 429])

    def test_reset_deletes_only_own_history(self):
        other, _ = make_user('other')
        ChatSession.objects.create(user=other, role='candidate')
        self.client.force_login(self.user)
        with patch('ai_assistant.services.llm.get_client', return_value=ScriptedClient(say('hello'))):
            self.post(self.client, {'message': 'hi'})
        self.assertEqual(ChatMessage.objects.count(), 2)
        self.assertEqual(self.client.post(reverse('ai_reset')).status_code, 200)
        self.assertEqual(ChatMessage.objects.count(), 0)
        self.assertEqual(ChatSession.objects.filter(user=other).count(), 1)

    def test_history_is_per_user(self):
        other, _ = make_user('other')
        self.client.force_login(self.user)
        with patch('ai_assistant.services.llm.get_client', return_value=ScriptedClient(say('secret reply'))):
            self.post(self.client, {'message': 'private question'})
        self.client.force_login(other)
        self.assertEqual(self.client.get(reverse('ai_history')).json()['messages'], [])


# ---------- orchestration ----------

@override_settings(GEMINI_API_KEY='test-key', AI_MAX_REQUESTS_PER_HOUR=100)
class OrchestrationTests(TestCase):
    def setUp(self):
        cache.clear()
        self.user, self.customer = make_user('asha')
        self.client.force_login(self.user)

    def chat(self, fake, message='find python jobs'):
        with patch('ai_assistant.services.llm.get_client', return_value=fake):
            return self.client.post(
                reverse('ai_chat'), json.dumps({'message': message}), content_type='application/json',
            )

    def test_tool_loop_returns_real_cards_and_saves_history(self):
        job = make_job()
        fake = ScriptedClient(call('search_jobs', keywords='python developer', location='Bengaluru'), say('Found one.'))
        response = self.chat(fake)
        data = response.json()
        self.assertEqual(data['reply'], 'Found one.')
        self.assertEqual(data['cards'][0]['title'], 'Python Developer')
        urls = [link['url'] for link in data['cards'][0]['links']]
        self.assertIn(reverse('apply_job', args=[job.id, 'asha']), urls)
        # the tool result went back to the model, echoing the call id
        sent = fake.calls[1]['contents'][-1]['parts'][0]['functionResponse']
        self.assertEqual(sent['id'], 'id-search_jobs')
        self.assertEqual(sent['response']['result']['jobs'][0]['job_id'], job.id)
        self.assertEqual(
            list(ChatMessage.objects.values_list('sender', flat=True)), ['user', 'assistant'],
        )

    def test_candidate_never_sees_or_runs_recruiter_tools(self):
        offered = {d['name'] for d in declarations_for('candidate')}
        self.assertTrue(offered.isdisjoint({'analyze_applicants', 'draft_job_posting', 'hiring_stats', 'list_my_jobs'}))
        fake = ScriptedClient(call('hiring_stats'), say('Sorry.'))
        self.chat(fake)
        result = fake.calls[1]['contents'][-1]['parts'][0]['functionResponse']['response']['result']
        self.assertIn('Unknown tool', result['error'])

    def test_identity_arguments_from_model_are_ignored(self):
        other, other_customer = make_user('victim')
        job = make_job()
        AppliedJob.objects.create(customer=other_customer, job=job)
        mine = make_job('My Job')
        AppliedJob.objects.create(customer=self.customer, job=mine)
        fake = ScriptedClient(
            call('get_my_applications', customer_id=other_customer.id, username='victim'), say('ok'),
        )
        self.chat(fake)
        result = fake.calls[1]['contents'][-1]['parts'][0]['functionResponse']['response']['result']
        self.assertEqual([a['job_title'] for a in result['applications']], ['My Job'])

    def test_tool_budget_then_final_answer_without_tools(self):
        make_job()
        fake = ScriptedClient(call('search_jobs'), call('search_jobs'), say('Here is what I found.'))
        with override_settings(AI_MAX_TOOL_ROUNDS=2):
            data = self.chat(fake).json()
        self.assertEqual(data['reply'], 'Here is what I found.')
        self.assertIsNone(fake.calls[-1]['tools'])

    def test_provider_error_returns_502_and_saves_nothing(self):
        class Broken:
            def generate(self, *a, **k):
                raise llm.LLMError('The AI service is busy right now.')

        response = self.chat(Broken())
        self.assertEqual(response.status_code, 502)
        self.assertEqual(ChatMessage.objects.count(), 0)

    def test_empty_model_reply_gets_fallback(self):
        self.assertIn('rephrase', self.chat(ScriptedClient(say(''))).json()['reply'])

    def test_system_prompt_is_role_specific(self):
        fake = ScriptedClient(say('hi'))
        self.chat(fake)
        self.assertIn('job candidate', fake.calls[0]['system'])
        self.assertNotIn('recruiter (or admin)', fake.calls[0]['system'])


# ---------- candidate tools ----------

class CandidateToolTests(TestCase):
    def setUp(self):
        self.user, self.customer = make_user(
            'asha', skills='Python, Django', professional_title='Backend developer',
            experience='2 years building Django APIs',
        )
        self.ctx = ctx_for(self.user, self.customer, 'candidate')

    def search(self, **args):
        with patch('ai_assistant.services.tools.candidate.fetch_arbeitnow_jobs', return_value=[]):
            return execute('search_jobs', args, self.ctx)

    def test_only_active_open_jobs(self):
        make_job('Open Python')
        make_job('Closed Python', job_status='Closed')
        make_job('Expired Python', application_deadline=timezone.localdate() - timedelta(days=1))
        make_job('Future Python', application_deadline=timezone.localdate() + timedelta(days=5))
        titles = {j['title'] for j in self.search(keywords='python').data['jobs']}
        self.assertEqual(titles, {'Open Python', 'Future Python'})

    def test_prefers_jobs_matching_every_term(self):
        make_job('Python Developer')
        make_job('Java Developer', skills='Java')
        result = self.search(keywords='python developer')
        self.assertEqual([j['title'] for j in result.data['jobs']], ['Python Developer'])
        self.assertFalse(result.data['partial_match'])

    def test_partial_match_is_flagged(self):
        make_job('Java Developer', skills='Java')
        result = self.search(keywords='python developer')
        self.assertTrue(result.data['partial_match'])
        self.assertEqual(result.data['total_found'], 1)

    def test_location_aliases_and_filter(self):
        make_job('Dev A', job_location='Bengaluru')
        make_job('Dev B', job_location='Delhi')
        titles = {j['title'] for j in self.search(location='Bangalore').data['jobs']}
        self.assertEqual(titles, {'Dev A'})

    def test_remote_and_employment_type(self):
        make_job('Remote Intern', employment_type='Internship', job_location='Remote')
        make_job('Office Intern', employment_type='Internship', job_location='Pune')
        make_job('Remote Full', employment_type='Full-Time', job_location='Remote')
        result = self.search(remote=True, employment_type='internships')
        self.assertEqual([j['title'] for j in result.data['jobs']], ['Remote Intern'])
        result = self.search(location='Remote', employment_type='Full-Time')
        self.assertEqual([j['title'] for j in result.data['jobs']], ['Remote Full'])

    def test_skills_argument_accepts_list_or_string(self):
        make_job('Django Dev', skills='Django')
        make_job('Rust Dev', skills='Rust')
        self.assertEqual(len(self.search(skills=['django']).data['jobs']), 1)
        self.assertEqual(len(self.search(skills='django, flask').data['jobs']), 1)

    def test_no_results_note(self):
        self.assertIn('broadening', self.search(keywords='cobol').data['note'])

    def test_garbage_arguments_do_not_crash(self):
        make_job()
        result = self.search(keywords=['x'], limit='lots', remote='maybe', location=None, skills=5)
        self.assertNotIn('error', result.data)

    def test_marks_applied_jobs_without_apply_link(self):
        job = make_job()
        AppliedJob.objects.create(customer=self.customer, job=job)
        card = self.search(keywords='python').cards[0]
        self.assertEqual(card['badge'], 'Applied')
        self.assertEqual([l['label'] for l in card['links']], ['View details'])

    def test_external_fallback_when_few_internal(self):
        external = [{
            'title': 'Python Engineer', 'company_name': 'Berlin GmbH', 'description': 'Django role',
            'location': 'Berlin', 'remote': True, 'url': 'https://example.com/j/1',
            'tags': ['python'], 'job_types': [], 'posted_at': None,
        }]
        with patch('ai_assistant.services.tools.candidate.fetch_arbeitnow_jobs', return_value=external):
            result = execute('search_jobs', {'keywords': 'python'}, self.ctx)
        self.assertEqual(result.cards[-1]['badge'], 'External listing')
        self.assertEqual(result.data['external_jobs'][0]['company'], 'Berlin GmbH')

    def test_external_failure_is_silent(self):
        with patch('ai_assistant.services.tools.candidate.fetch_arbeitnow_jobs', side_effect=ArbeitNowAPIError('down')):
            result = execute('search_jobs', {'keywords': 'python'}, self.ctx)
        self.assertEqual(result.data['showing'], 0)

    def test_get_job_details_unknown_id(self):
        self.assertIn('No job', execute('get_job_details', {'job_id': 9999}, self.ctx).data['error'])
        self.assertIn('No job', execute('get_job_details', {'job_id': 'abc'}, self.ctx).data['error'])

    def test_my_applications_only_own_with_meaning(self):
        other, other_customer = make_user('other')
        job = make_job()
        AppliedJob.objects.create(customer=other_customer, job=job)
        AppliedJob.objects.create(customer=self.customer, job=job, status='Shortlisted')
        data = execute('get_my_applications', {}, self.ctx).data
        self.assertEqual(data['total'], 1)
        self.assertIn('move forward', data['applications'][0]['what_it_means'])
        self.assertEqual(execute('get_my_applications', {'status': 'rejected'}, self.ctx).data['total'], 0)

    def test_profile_excludes_contact_details(self):
        data = execute('get_my_profile', {}, self.ctx).data
        flat = json.dumps(data)
        self.assertNotIn('9999999999', flat)
        self.assertNotIn('example.com', flat)
        self.assertEqual(data['skills'], ['python', 'django'])

    def test_match_uses_profile_skills(self):
        job = make_job(skills='Python, Django, SQL, AWS')
        data = execute('match_me_to_job', {'job_id': job.id}, self.ctx).data
        self.assertEqual(data['score'], 50)
        self.assertEqual(data['matched_skills'], ['python', 'django'])
        self.assertEqual(data['missing_skills'], ['sql', 'aws'])

    def test_match_with_empty_profile_asks_to_complete_it(self):
        user, customer = make_user('blank')
        result = execute('match_me_to_job', {'job_id': make_job().id}, ctx_for(user, customer, 'candidate'))
        self.assertIn('profile', result.data['error'])
        self.assertEqual(result.cards[0]['title'], 'Complete your profile')

    def test_recommend_sorted_and_skips_applied(self):
        best = make_job('Best', skills='Python, Django')
        okay = make_job('Okay', skills='Python, Go, Rust, SQL')
        applied = make_job('Already', skills='Python, Django')
        make_job('None', skills='Cobol')
        AppliedJob.objects.create(customer=self.customer, job=applied)
        data = execute('recommend_jobs', {}, self.ctx).data
        self.assertEqual([r['title'] for r in data['recommendations']], ['Best', 'Okay'])
        self.assertEqual(data['recommendations'][0]['match']['score'], 100)


@override_settings(MEDIA_ROOT=TemporaryDirectory().name)
class ResumeMatchingTests(TestCase):
    def test_resume_text_adds_matches_beyond_profile_skills(self):
        user, customer = make_user('asha', skills='Python')
        customer.resume.save('cv.docx', ContentFile(make_docx('Built services on AWS with PostgreSQL')))
        job = make_job(skills='Python, SQL, AWS, Postgres')
        profile = load_candidate_profile(customer)
        result = score_job(profile, job)
        self.assertTrue(profile.resume_text_found)
        self.assertEqual(result.matched, ['python', 'aws', 'postgresql'])
        self.assertEqual(result.missing, ['sql'])

    def test_application_resume_is_used_for_that_application(self):
        user, customer = make_user('asha', skills='')
        job = make_job(skills='Kubernetes')
        application = AppliedJob.objects.create(customer=customer, job=job)
        application.resume.save('cv.pdf', ContentFile(make_pdf('Ran Kubernetes clusters')))
        result = score_job(load_candidate_profile(customer, application.resume), job)
        self.assertEqual(result.score, 100)

    def test_missing_resume_file_does_not_crash(self):
        user, customer = make_user('asha', skills='Python')
        customer.resume.name = 'candidate-resumes/does-not-exist.pdf'
        self.assertFalse(load_candidate_profile(customer).resume_text_found)


# ---------- recruiter tools ----------

class RecruiterToolTests(TestCase):
    def setUp(self):
        self.rec_user, self.rec = make_user('rec', role=Customer.RECRUITER, company_legal_name='Acme Pvt Ltd')
        self.other_user, self.other_rec = make_user('rec2', role=Customer.RECRUITER)
        self.ctx = ctx_for(self.rec_user, self.rec, 'recruiter', session={})
        self.job = make_job(recruiter=self.rec, skills='Python, Django, SQL')
        self.other_job = make_job('Other Job', recruiter=self.other_rec)

    def apply(self, username, status='Submitted', **profile):
        user, customer = make_user(username, **profile)
        return AppliedJob.objects.create(customer=customer, job=self.job, status=status)

    def test_list_my_jobs_only_own(self):
        self.apply('a')
        data = execute('list_my_jobs', {}, self.ctx).data
        self.assertEqual([j['job_id'] for j in data['jobs']], [self.job.id])
        self.assertEqual(data['jobs'][0]['applications'], 1)

    def test_cannot_analyze_someone_elses_job(self):
        result = execute('analyze_applicants', {'job_id': self.other_job.id}, self.ctx)
        self.assertIn('among your postings', result.data['error'])

    def test_staff_can_analyze_any_job(self):
        staff, _ = make_user('boss', staff=True)
        result = execute('analyze_applicants', {'job_id': self.other_job.id}, ctx_for(staff, None, 'recruiter'))
        self.assertNotIn('among your postings', json.dumps(result.data))

    def test_analysis_ranks_stores_and_never_changes_status(self):
        strong = self.apply('strong', skills='Python, Django, SQL', professional_title='Backend dev')
        weak = self.apply('weak', skills='Python')
        none = self.apply('none', skills='Cooking')
        data = execute('analyze_applicants', {'job_id': self.job.id}, self.ctx).data
        self.assertEqual([c['candidate'] for c in data['ranked_candidates']], ['strong', 'weak', 'none'])
        self.assertEqual(data['ranked_candidates'][1]['missing_skills'], ['django', 'sql'])
        self.assertEqual(ApplicationAnalysis.objects.get(application=strong).match_score, 100)
        self.assertEqual(ApplicationAnalysis.objects.get(application=none).match_score, 0)
        for application in (strong, weak, none):
            application.refresh_from_db()
            self.assertEqual(application.status, 'Submitted')

    def test_reanalysis_updates_instead_of_duplicating(self):
        application = self.apply('a', skills='Python')
        execute('analyze_applicants', {'job_id': self.job.id}, self.ctx)
        application.customer.skills = 'Python, Django, SQL'
        application.customer.save()
        execute('analyze_applicants', {'job_id': self.job.id}, self.ctx)
        self.assertEqual(ApplicationAnalysis.objects.count(), 1)
        self.assertEqual(ApplicationAnalysis.objects.get().match_score, 100)

    def test_analysis_output_has_no_contact_details(self):
        self.apply('a', skills='Python')
        result = execute('analyze_applicants', {'job_id': self.job.id}, self.ctx)
        flat = json.dumps(result.data) + json.dumps(result.cards)
        self.assertNotIn('9999999999', flat)
        self.assertNotIn('@example.com', flat)

    def test_job_without_required_skills_cannot_be_scored(self):
        job = make_job('Vague', skills='', recruiter=self.rec)
        self.assertIn('no required skills', execute('analyze_applicants', {'job_id': job.id}, self.ctx).data['error'])

    def test_draft_saved_in_session_and_prefills_form_once(self):
        session = {}
        ctx = ctx_for(self.rec_user, self.rec, 'recruiter', session=session)
        result = execute('draft_job_posting', {
            'job_title': 'Platform Engineer', 'job_description': 'Own our APIs.\n\n- Django\n- SQL',
            'required_skills': ['Python', 'Django'], 'employment_type': 'Contract', 'number_of_openings': 'two',
        }, ctx)
        draft = session['ai_job_draft']
        self.assertEqual(draft['company_name'], 'Acme Pvt Ltd')
        self.assertEqual(draft['employment_type'], 'Full-Time')  # invalid value falls back
        self.assertEqual(draft['number_of_openings'], 1)
        self.assertIn('salary', result.data['fields_still_empty'])
        self.assertEqual(JobNotification.objects.filter(job_title='Platform Engineer').count(), 0)  # nothing posted

    def test_draft_requires_title_and_description(self):
        self.assertIn('required', execute('draft_job_posting', {'job_title': 'X'}, self.ctx).data['error'])

    def test_stats(self):
        self.apply('a', skills='Python')
        self.apply('b', status='Shortlisted', skills='Python, SQL')
        old = self.apply('c', status='Rejected', skills='Python')
        AppliedJob.objects.filter(pk=old.pk).update(applied_at=timezone.now() - timedelta(days=30))
        make_job('Empty', recruiter=self.rec)
        data = execute('hiring_stats', {'days': 7}, self.ctx).data
        self.assertEqual(data['applications_total'], 3)
        self.assertEqual(data['applications_in_window'], 2)
        self.assertEqual(data['applications_by_status'], {'Submitted': 1, 'Shortlisted': 1, 'Rejected': 1})
        self.assertEqual(data['jobs_without_applications'], 1)
        self.assertEqual(data['top_applicant_skills'][0], ('python', 3))

    def test_stats_for_foreign_job_denied(self):
        self.assertIn('error', execute('hiring_stats', {'job_id': self.other_job.id}, self.ctx).data)

    def test_recruiter_cannot_use_candidate_tools(self):
        self.assertIn('Unknown tool', execute('search_jobs', {}, self.ctx).data['error'])

    def test_every_tool_has_a_valid_declaration(self):
        for tool in ALL_TOOLS.values():
            declaration = tool.declaration()
            self.assertTrue(declaration['description'])
            for name in tool.required:
                self.assertIn(name, tool.properties)


@override_settings(GEMINI_API_KEY='k')
class DraftPrefillViewTests(TestCase):
    def setUp(self):
        self.user, self.rec = make_user('rec', role=Customer.RECRUITER)
        self.client.force_login(self.user)

    def test_prefill_round_trip(self):
        session = self.client.session
        session['ai_job_draft'] = {'job_title': 'Drafted Title', 'required_skills': 'Python'}
        session.save()
        page = self.client.get(reverse('open_add_job'))
        self.assertNotContains(page, 'Drafted Title')  # not without the flag
        page = self.client.get(reverse('open_add_job') + '?ai_draft=1')
        self.assertContains(page, 'Drafted Title')
        page = self.client.get(reverse('open_add_job') + '?ai_draft=1')
        self.assertNotContains(page, 'Drafted Title')  # consumed once

    def test_end_to_end_draft_via_chat_then_post(self):
        fake = ScriptedClient(
            call('draft_job_posting', job_title='Python Developer', job_description='Great role.',
                 required_skills=['Python', 'SQL'], job_location='Bengaluru', salary_package='12 LPA',
                 experience_required='2 years'),
            say('Draft ready.'),
        )
        with patch('ai_assistant.services.llm.get_client', return_value=fake):
            data = self.client.post(
                reverse('ai_chat'), json.dumps({'message': 'draft a python job'}), content_type='application/json',
            ).json()
        link = data['cards'][0]['links'][0]['url']
        page = self.client.get(link)
        self.assertContains(page, 'Python Developer')
        self.assertContains(page, 'Great role.')


class WidgetPlacementTests(TestCase):
    def test_widget_on_candidate_and_recruiter_pages_not_on_signin(self):
        user, _ = make_user('asha')
        rec_user, _ = make_user('rec', role=Customer.RECRUITER)
        self.assertNotContains(self.client.get(reverse('open_signin')), 'jobify-ai')
        self.client.force_login(user)
        with patch('delivery.views.fetch_arbeitnow_jobs', return_value=[]):
            page = self.client.get(reverse('jobseeker_home', args=['asha']))
        self.assertContains(page, 'id="jobify-ai"')
        self.assertContains(page, reverse('ai_chat'))
        self.client.force_login(rec_user)
        self.assertContains(self.client.get(reverse('show_job')), 'id="jobify-ai"')


# ---------- Gemini client (HTTP mocked) ----------

class FakeHTTPResponse:
    def __init__(self, status=200, payload=None):
        self.status_code = status
        self._payload = payload if payload is not None else {}

    def json(self):
        if self._payload is ValueError:
            raise ValueError('bad json')
        return self._payload


class GeminiClientTests(TestCase):
    def client_obj(self):
        return llm.GeminiClient(api_key='secret-key', model='gemini-test', timeout=5)

    def test_parses_text_and_function_calls_and_skips_thoughts(self):
        payload = {'candidates': [{'content': {'role': 'model', 'parts': [
            {'text': 'thinking...', 'thought': True},
            {'text': 'Hello'},
            {'functionCall': {'name': 'search_jobs', 'args': {'keywords': 'python'}, 'id': 'c1'}},
        ]}}]}
        with patch('ai_assistant.services.llm.requests.post', return_value=FakeHTTPResponse(200, payload)) as post:
            response = self.client_obj().generate('sys', [{'role': 'user', 'parts': [{'text': 'hi'}]}], [{'name': 'search_jobs'}])
        self.assertEqual(response.text, 'Hello')
        self.assertEqual(response.function_calls[0].args, {'keywords': 'python'})
        self.assertEqual(response.function_calls[0].id, 'c1')
        self.assertEqual(response.content['role'], 'model')
        kwargs = post.call_args.kwargs
        self.assertEqual(kwargs['headers']['x-goog-api-key'], 'secret-key')
        self.assertNotIn('secret-key', json.dumps(kwargs['json']))
        self.assertIn('gemini-test:generateContent', post.call_args.args[0])
        self.assertEqual(kwargs['json']['tools'], [{'functionDeclarations': [{'name': 'search_jobs'}]}])

    def test_retries_once_on_503_then_succeeds(self):
        ok = FakeHTTPResponse(200, {'candidates': [{'content': {'parts': [{'text': 'ok'}]}}]})
        with patch('ai_assistant.services.llm.time.sleep'), \
                patch('ai_assistant.services.llm.requests.post', side_effect=[FakeHTTPResponse(503), ok]) as post:
            self.assertEqual(self.client_obj().generate('s', []).text, 'ok')
        self.assertEqual(post.call_count, 2)

    def test_rate_limit_and_auth_errors_are_user_safe(self):
        with patch('ai_assistant.services.llm.time.sleep'):
            with patch('ai_assistant.services.llm.requests.post', return_value=FakeHTTPResponse(429)):
                with self.assertRaisesMessage(llm.LLMError, 'busy'):
                    self.client_obj().generate('s', [])
            with patch('ai_assistant.services.llm.requests.post', return_value=FakeHTTPResponse(403)):
                with self.assertLogs('ai_assistant.services.llm', level='ERROR') as logs:
                    with self.assertRaises(llm.LLMError) as caught:
                        self.client_obj().generate('s', [])
        self.assertNotIn('secret-key', str(caught.exception))
        self.assertNotIn('secret-key', ' '.join(logs.output))

    def test_network_failure_and_empty_candidates(self):
        import requests as real_requests
        with patch('ai_assistant.services.llm.time.sleep'), patch(
            'ai_assistant.services.llm.requests.post', side_effect=real_requests.ConnectionError('boom'),
        ), self.assertLogs('ai_assistant.services.llm', level='WARNING'):
            with self.assertRaisesMessage(llm.LLMError, 'could not be reached'):
                self.client_obj().generate('s', [])
        with patch('ai_assistant.services.llm.requests.post', return_value=FakeHTTPResponse(200, {'candidates': []})):
            with self.assertRaisesMessage(llm.LLMError, 'did not return'):
                self.client_obj().generate('s', [])

    @override_settings(GEMINI_API_KEY='')
    def test_get_client_requires_key(self):
        with self.assertRaises(llm.LLMNotConfigured):
            llm.get_client()
