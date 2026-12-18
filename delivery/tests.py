from datetime import timedelta
from tempfile import TemporaryDirectory
from unittest.mock import Mock, patch

from django.core import mail
from django.core.cache import cache
from django.contrib.auth import get_user_model
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import Client, TestCase, override_settings
from django.urls import reverse
from django.utils import timezone

from .forms import ApplicationForm
from .arbeitnow import (
    ARBEITNOW_API_URL,
    ARBEITNOW_CACHE_KEY,
    ARBEITNOW_STALE_CACHE_KEY,
    ArbeitNowAPIError,
    fetch_arbeitnow_jobs,
)
from .models import AppliedJob, Customer, JobNotification, SavedJob


@override_settings(EMAIL_BACKEND='django.core.mail.backends.locmem.EmailBackend')
class JobDetailsViewTests(TestCase):
    def setUp(self):
        User = get_user_model()
        self.user = User.objects.create_user(
            username='Krish',
            email='krish@example.com',
            password='secret',
        )
        self.customer = Customer.objects.create(
            user=self.user,
            mobile='1234567890',
            address='Example address',
        )
        self.client.force_login(self.user)
        arbeitnow_fetch_patcher = patch(
            'delivery.views.fetch_arbeitnow_jobs',
            return_value=[],
        )
        arbeitnow_fetch_patcher.start()
        self.addCleanup(arbeitnow_fetch_patcher.stop)
        self.job = JobNotification.objects.create(
            job_title='Software Engineer',
            company_name='Example Corp',
            job_description='Build software.',
            job_role='Developer',
            required_skills='Python',
            experience_required='2 years',
            job_location='Remote',
            salary_package='$100,000',
            apply_link='https://example.com/apply',
        )

    def test_job_details_renders_job_and_apply_link(self):
        AppliedJob.objects.create(customer=self.customer, job=self.job)
        response = self.client.get(reverse('job_details', args=[self.job.id, 'Krish']))

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, 'Software Engineer')
        self.assertContains(response, 'Logged in as: Krish')
        self.assertContains(response, 'Already Applied')
        self.assertContains(response, 'Save / Bookmark Job')
        self.assertContains(response, 'href="https://example.com/apply"')

    def test_signin_authenticates_and_renders_jobseeker_home(self):
        self.client.logout()
        response = self.client.post(reverse('signin'), {
            'username': 'Krish',
            'password': 'secret',
        })

        self.assertRedirects(
            response,
            reverse('job_seeker_home', args=[self.customer.username]),
        )
        self.assertContains(
            self.client.get(reverse('job_seeker_home', args=[self.customer.username])),
            'Save Job',
        )

    def test_stale_signin_csrf_token_returns_to_fresh_signin_form(self):
        csrf_client = Client(enforce_csrf_checks=True)
        csrf_client.get(reverse('open_signin'))
        stale_token = csrf_client.cookies['csrftoken'].value

        login_response = csrf_client.post(reverse('signin'), {
            'csrfmiddlewaretoken': stale_token,
            'username': 'Krish',
            'password': 'secret',
        })

        self.assertEqual(login_response.status_code, 302)
        self.assertNotEqual(
            csrf_client.cookies['csrftoken'].value,
            stale_token,
        )

        stale_response = csrf_client.post(reverse('signin'), {
            'csrfmiddlewaretoken': stale_token,
            'username': 'Krish',
            'password': 'secret',
        })
        self.assertRedirects(
            stale_response,
            reverse('open_signin'),
            fetch_redirect_response=False,
        )

        fresh_form = csrf_client.get(reverse('open_signin'))
        self.assertContains(fresh_form, 'Your sign-in form is out of date.')

        fresh_token = csrf_client.cookies['csrftoken'].value
        fresh_response = csrf_client.post(reverse('signin'), {
            'csrfmiddlewaretoken': fresh_token,
            'username': 'Krish',
            'password': 'secret',
        })
        self.assertEqual(fresh_response.status_code, 302)

    def test_signup_hashes_password_and_starts_a_session(self):
        self.client.logout()
        long_address = (
            'Apartment 12, Example Street, Neighborhood, City, State, '
            'Country, Postal Code 123456'
        )
        response = self.client.post(reverse('signup'), {
            'username': 'NewCandidate',
            'password1': 'Blue-Comet!47-Maple',
            'password2': 'Blue-Comet!47-Maple',
            'email': 'new@example.com',
            'mobile': '1234567890',
            'address': long_address,
            'role': Customer.CANDIDATE,
        })

        self.assertRedirects(
            response,
            reverse('job_seeker_home', args=['NewCandidate']),
        )
        user = get_user_model().objects.get(username='NewCandidate')
        self.assertTrue(user.check_password('Blue-Comet!47-Maple'))
        self.assertNotEqual(user.password, 'Blue-Comet!47-Maple')
        self.assertFalse(user.is_staff)
        self.assertTrue(self.client.session.get('_auth_user_id'))
        self.assertEqual(Customer.objects.get(user=user).address, long_address)

    def test_recruiter_signup_requires_staff_approval(self):
        self.client.logout()
        response = self.client.post(reverse('signup'), {
            'username': 'RecruiterRequest',
            'password1': 'Blue-Comet!47-Maple',
            'password2': 'Blue-Comet!47-Maple',
            'email': 'recruiter@example.com',
            'mobile': '1234567890',
            'address': 'Office address',
            'role': 'recruiter',
            'company_legal_name': 'Recruiter Company Ltd',
            'company_website': 'https://recruiter.example.com',
            'company_registration_number': 'REG-12345',
            'business_email': 'hiring@recruiter.example.com',
        })

        self.assertRedirects(response, reverse('recruiter_pending'))
        customer = Customer.objects.get(user__username='RecruiterRequest')
        self.assertEqual(customer.role, Customer.RECRUITER_PENDING)
        self.assertEqual(customer.company_legal_name, 'Recruiter Company Ltd')
        self.assertEqual(
            customer.company_registration_number,
            'REG-12345',
        )

        staff_user = get_user_model().objects.create_user(
            username='staff',
            password='secret',
            is_staff=True,
        )
        self.client.force_login(staff_user)
        request_page = self.client.get(reverse('recruiter_requests'))
        self.assertContains(request_page, 'Recruiter Company Ltd')
        self.assertContains(request_page, 'hiring@recruiter.example.com')
        approval = self.client.post(
            reverse('approve_recruiter', args=[customer.id])
        )
        self.assertRedirects(approval, reverse('recruiter_requests'))
        customer.refresh_from_db()
        self.assertEqual(customer.role, Customer.RECRUITER)

        self.client.force_login(customer.user)
        self.assertEqual(self.client.get(reverse('open_add_job')).status_code, 200)

    def test_recruiter_signup_requires_company_verification_details(self):
        response = self.client.post(reverse('signup'), {
            'username': 'IncompleteRecruiter',
            'password1': 'Blue-Comet!47-Maple',
            'password2': 'Blue-Comet!47-Maple',
            'email': 'incomplete@example.com',
            'mobile': '1234567890',
            'address': 'Office address',
            'role': 'recruiter',
        })

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, 'required for recruiter verification')
        self.assertFalse(get_user_model().objects.filter(username='IncompleteRecruiter').exists())

    def test_job_seeker_cannot_access_another_users_profile(self):
        other_user = get_user_model().objects.create_user(
            username='OtherCandidate',
            password='secret',
        )
        Customer.objects.create(
            user=other_user,
            mobile='9876543210',
            address='Other address',
        )

        response = self.client.get(
            reverse('job_seeker_home', args=['OtherCandidate'])
        )

        self.assertEqual(response.status_code, 404)

    def test_admin_views_require_staff_role(self):
        response = self.client.get(reverse('admin_home'))

        self.assertEqual(response.status_code, 302)
        self.assertTrue(response.url.startswith(reverse('open_signin')))
        self.assertEqual(self.client.get(reverse('show_job')).status_code, 403)
        self.assertEqual(self.client.get(reverse('open_add_job')).status_code, 403)

    def test_anonymous_users_are_redirected_to_signin(self):
        self.client.logout()

        response = self.client.get(
            reverse('job_seeker_home', args=[self.customer.username])
        )

        self.assertEqual(response.status_code, 302)
        self.assertTrue(response.url.startswith(reverse('open_signin')))

    def test_signout_clears_the_authenticated_session(self):
        response = self.client.get(reverse('signout'))

        self.assertRedirects(response, reverse('open_signin'))
        self.assertNotIn('_auth_user_id', self.client.session)

    def test_admin_can_view_candidate_applications(self):
        AppliedJob.objects.create(customer=self.customer, job=self.job)
        admin_user = get_user_model().objects.create_user(
            username='recruiter',
            email='recruiter@example.com',
            password='secret',
            is_staff=True,
        )
        self.client.force_login(admin_user)

        dashboard_response = self.client.get(reverse('admin_home'))
        self.assertContains(
            dashboard_response,
            f'href="{reverse("candidate_applications")}"',
        )

        response = self.client.get(reverse('candidate_applications'))

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, 'Candidate Applications (1)')
        self.assertContains(response, 'Krish')
        self.assertContains(response, 'krish@example.com')
        self.assertContains(response, 'Software Engineer')
        self.assertContains(response, 'Example Corp')
        self.assertContains(response, 'Submitted')

    def test_staff_signin_redirects_to_admin_dashboard(self):
        get_user_model().objects.create_user(
            username='recruiter',
            password='secret',
            is_staff=True,
        )
        self.client.logout()

        response = self.client.post(reverse('signin'), {
            'username': 'recruiter',
            'password': 'secret',
        })

        self.assertRedirects(response, reverse('admin_home'))

    def test_save_job_is_persisted_and_can_be_removed(self):
        save_url = reverse('save_job', args=[self.job.id, self.customer.username])
        response = self.client.post(save_url)

        self.assertRedirects(
            response,
            reverse('job_details', args=[self.job.id, self.customer.username]),
        )
        self.assertEqual(SavedJob.objects.filter(customer=self.customer, job=self.job).count(), 1)

        self.client.post(save_url)
        self.assertEqual(SavedJob.objects.filter(customer=self.customer, job=self.job).count(), 1)

        details_response = self.client.get(
            reverse('job_details', args=[self.job.id, self.customer.username])
        )
        self.assertContains(details_response, 'Remove Bookmark')

        saved_response = self.client.get(
            reverse('saved_jobs', args=[self.customer.username])
        )
        self.assertContains(saved_response, 'Software Engineer')
        self.assertContains(
            saved_response,
            reverse('jobseeker_home', args=[self.customer.username]),
        )

        remove_response = self.client.post(
            reverse('remove_saved_job', args=[self.job.id, self.customer.username])
        )
        self.assertRedirects(
            remove_response,
            reverse('saved_jobs', args=[self.customer.username]),
        )
        self.assertFalse(SavedJob.objects.filter(customer=self.customer, job=self.job).exists())
        empty_saved_response = self.client.get(
            reverse('saved_jobs', args=[self.customer.username])
        )
        self.assertContains(empty_saved_response, 'You have not bookmarked any jobs yet.')

    def test_apply_job_creates_application_and_redirects_home(self):
        apply_url = reverse('apply_job', args=[self.job.id, self.customer.username])
        form_response = self.client.get(apply_url)
        self.assertEqual(form_response.status_code, 200)
        self.assertContains(form_response, 'enctype="multipart/form-data"')

        response = self.client.post(apply_url)

        self.assertRedirects(
            response,
            reverse('application_history', args=[self.customer.username]),
        )
        self.assertTrue(AppliedJob.objects.filter(customer=self.customer, job=self.job).exists())

    def test_expired_job_is_closed_and_cannot_accept_applications(self):
        self.job.application_deadline = timezone.localdate() - timedelta(days=1)
        self.job.save(update_fields=['application_deadline'])
        apply_url = reverse('apply_job', args=[self.job.id, self.customer.username])

        response = self.client.post(apply_url)

        self.assertRedirects(
            response,
            reverse('job_details', args=[self.job.id, self.customer.username]),
        )
        self.assertFalse(
            AppliedJob.objects.filter(customer=self.customer, job=self.job).exists()
        )
        self.assertContains(
            self.client.get(reverse('job_details', args=[self.job.id, self.customer.username])),
            'Applications Closed',
        )
        self.assertContains(
            self.client.get(reverse('job_seeker_home', args=[self.customer.username])),
            'Applications Closed',
        )

    def test_deadline_today_remains_open_through_the_deadline_date(self):
        self.job.application_deadline = timezone.localdate()
        self.job.save(update_fields=['application_deadline'])

        self.assertTrue(self.job.accepts_applications)
        self.assertEqual(self.job.effective_status, 'Active')

    def test_resume_upload_validation_and_private_download(self):
        apply_url = reverse('apply_job', args=[self.job.id, self.customer.username])
        valid_pdf = SimpleUploadedFile(
            'resume.pdf',
            b'%PDF-1.4 candidate resume',
            content_type='application/pdf',
        )
        response = self.client.post(apply_url, {'resume': valid_pdf})
        self.assertRedirects(
            response,
            reverse('application_history', args=[self.customer.username]),
        )
        application = AppliedJob.objects.get(customer=self.customer, job=self.job)
        self.assertTrue(application.resume)

        try:
            download = self.client.get(
                reverse('resume_download', args=[application.id])
            )
            self.assertEqual(download.status_code, 200)
            self.assertIn('attachment;', download['Content-Disposition'])
            self.assertTrue(b''.join(download.streaming_content).startswith(b'%PDF-'))
            download.close()

            recruiter_user = get_user_model().objects.create_user(
                username='ResumeRecruiter',
                password='secret',
            )
            recruiter = Customer.objects.create(
                user=recruiter_user,
                mobile='1111111111',
                address='Hiring office',
                role=Customer.RECRUITER,
            )
            self.job.posted_by = recruiter
            self.job.save(update_fields=['posted_by'])
            self.client.force_login(recruiter_user)
            recruiter_download = self.client.get(
                reverse('resume_download', args=[application.id])
            )
            self.assertEqual(recruiter_download.status_code, 200)
            recruiter_download.close()

            other_user = get_user_model().objects.create_user(
                username='OtherCandidate',
                password='secret',
            )
            Customer.objects.create(
                user=other_user,
                mobile='2222222222',
                address='Other address',
            )
            self.client.force_login(other_user)
            denied_download = self.client.get(
                reverse('resume_download', args=[application.id])
            )
            self.assertEqual(denied_download.status_code, 403)
        finally:
            application.resume.delete(save=False)

    def test_resume_upload_rejects_mismatched_file_content(self):
        invalid_pdf = SimpleUploadedFile(
            'not-a-resume.pdf',
            b'not a PDF',
            content_type='application/pdf',
        )
        form = ApplicationForm(files={'resume': invalid_pdf})

        self.assertFalse(form.is_valid())
        self.assertIn('resume', form.errors)

    def test_resume_upload_rejects_files_over_five_megabytes(self):
        oversized_pdf = SimpleUploadedFile(
            'oversized.pdf',
            b'%PDF-' + b'x' * (5 * 1024 * 1024),
            content_type='application/pdf',
        )
        form = ApplicationForm(files={'resume': oversized_pdf})

        self.assertFalse(form.is_valid())
        self.assertIn('5 MB or smaller', str(form.errors['resume']))

    def test_candidate_profile_resume_is_reused_for_applications(self):
        with TemporaryDirectory() as media_root:
            with self.settings(MEDIA_ROOT=media_root):
                profile_url = reverse(
                    'candidate_profile',
                    args=[self.customer.username],
                )
                self.assertEqual(self.client.get(profile_url).status_code, 200)
                profile_pdf = SimpleUploadedFile(
                    'profile.pdf',
                    b'%PDF-1.4 reusable profile resume',
                    content_type='application/pdf',
                )
                profile_response = self.client.post(profile_url, {
                    'mobile': self.customer.mobile,
                    'address': self.customer.address,
                    'professional_title': 'Backend Developer',
                    'professional_summary': 'Builds reliable web services.',
                    'skills': 'Python, Django, SQL',
                    'experience': 'Three years of backend development.',
                    'portfolio_url': 'https://portfolio.example.com',
                    'resume': profile_pdf,
                })
                self.assertRedirects(profile_response, profile_url)
                self.customer.refresh_from_db()
                profile_resume_name = self.customer.resume.name
                self.assertTrue(self.customer.resume.storage.exists(profile_resume_name))

                download = self.client.get(
                    reverse(
                        'candidate_resume_download',
                        args=[self.customer.username],
                    )
                )
                self.assertEqual(download.status_code, 200)
                self.assertTrue(
                    b''.join(download.streaming_content).startswith(b'%PDF-')
                )
                download.close()

                other_user = get_user_model().objects.create_user(
                    username='ProfileResumeOther',
                    password='secret',
                )
                Customer.objects.create(
                    user=other_user,
                    mobile='2222222222',
                    address='Other address',
                )
                self.client.force_login(other_user)
                self.assertEqual(
                    self.client.get(
                        reverse(
                            'candidate_resume_download',
                            args=[self.customer.username],
                        )
                    ).status_code,
                    404,
                )
                self.client.force_login(self.user)
                self.assertContains(
                    self.client.get(
                        reverse('apply_job', args=[self.job.id, self.customer.username])
                    ),
                    'Your saved profile resume will be used',
                )

                apply_response = self.client.post(
                    reverse('apply_job', args=[self.job.id, self.customer.username])
                )
                self.assertRedirects(
                    apply_response,
                    reverse('application_history', args=[self.customer.username]),
                )
                application = AppliedJob.objects.get(
                    customer=self.customer,
                    job=self.job,
                )
                self.assertTrue(application.resume)
                self.assertNotEqual(application.resume.name, profile_resume_name)
                self.assertTrue(
                    application.resume.storage.exists(application.resume.name)
                )
                with application.resume.open('rb') as saved_application_resume:
                    self.assertEqual(
                        saved_application_resume.read(),
                        b'%PDF-1.4 reusable profile resume',
                    )
                self.assertContains(
                    self.client.get(
                        reverse('application_history', args=[self.customer.username])
                    ),
                    'Submitted',
                )

    def test_recruiter_can_manage_own_job_applications_only(self):
        recruiter_user = get_user_model().objects.create_user(
            username='HiringManager',
            password='secret',
        )
        recruiter = Customer.objects.create(
            user=recruiter_user,
            mobile='1111111111',
            address='Hiring office',
            role=Customer.RECRUITER,
        )
        owned_job = JobNotification.objects.create(
            job_title='Backend Engineer',
            company_name='Hiring Corp',
            job_description='Build services.',
            job_role='Engineer',
            required_skills='Python',
            experience_required='2 years',
            job_location='Remote',
            salary_package='$100,000',
            posted_by=recruiter,
        )
        application = AppliedJob.objects.create(
            customer=self.customer,
            job=owned_job,
        )

        other_user = get_user_model().objects.create_user(
            username='OtherRecruiter',
            password='secret',
        )
        other_recruiter = Customer.objects.create(
            user=other_user,
            mobile='2222222222',
            address='Other office',
            role=Customer.RECRUITER,
        )
        other_job = JobNotification.objects.create(
            job_title='Designer',
            company_name='Other Corp',
            job_description='Design products.',
            job_role='Designer',
            required_skills='Figma',
            experience_required='3 years',
            job_location='Pune',
            salary_package='$80,000',
            posted_by=other_recruiter,
        )

        self.client.force_login(recruiter_user)
        response = self.client.get(
            reverse('recruiter_applications', args=[owned_job.id])
        )
        self.assertContains(response, 'Krish')
        self.assertEqual(
            self.client.get(reverse('open_update_job', args=[self.job.id])).status_code,
            404,
        )
        self.assertEqual(
            self.client.get(reverse('recruiter_applications', args=[other_job.id])).status_code,
            404,
        )

        status_response = self.client.post(
            reverse('update_application_status', args=[application.id]),
            {'status': 'Shortlisted'},
        )
        self.assertRedirects(
            status_response,
            reverse('recruiter_applications', args=[owned_job.id]),
        )
        application.refresh_from_db()
        self.assertEqual(application.status, 'Shortlisted')
        self.assertEqual(len(mail.outbox), 1)
        self.assertEqual(mail.outbox[0].to, ['krish@example.com'])
        self.assertIn('Shortlisted', mail.outbox[0].body)

    def test_unchanged_application_status_does_not_send_email(self):
        recruiter_user = get_user_model().objects.create_user(
            username='StatusManager',
            password='secret',
        )
        recruiter = Customer.objects.create(
            user=recruiter_user,
            mobile='1111111111',
            address='Hiring office',
            role=Customer.RECRUITER,
        )
        self.job.posted_by = recruiter
        self.job.save(update_fields=['posted_by'])
        application = AppliedJob.objects.create(
            customer=self.customer,
            job=self.job,
            status='Submitted',
        )
        self.client.force_login(recruiter_user)

        response = self.client.post(
            reverse('update_application_status', args=[application.id]),
            {'status': 'Submitted'},
        )

        self.assertRedirects(
            response,
            reverse('recruiter_applications', args=[self.job.id]),
        )
        self.assertEqual(mail.outbox, [])

    def test_job_posting_form_validates_required_and_numeric_fields(self):
        staff_user = get_user_model().objects.create_user(
            username='staff',
            password='secret',
            is_staff=True,
        )
        self.client.force_login(staff_user)
        response = self.client.post(reverse('add_job'), {
            'job_title': 'Bad job',
            'company_name': 'Test Corp',
            'job_role': 'Engineer',
            'employment_type': 'Full-Time',
            'experience_required': '2 years',
            'job_location': 'Remote',
            'salary_package': '$10',
            'number_of_openings': '0',
            'job_status': 'Active',
            'required_skills': 'Python',
            'job_description': 'A test job.',
        })

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, 'Ensure this value is greater than or equal to 1.')
        self.assertFalse(JobNotification.objects.filter(job_title='Bad job').exists())

    def test_job_listing_paginates_results(self):
        for index in range(11):
            JobNotification.objects.create(
                job_title=f'Job {index}',
                company_name=f'Company {index}',
                job_description='Description.',
                job_role='Role',
                required_skills='Skill',
                experience_required='1 year',
                job_location='Remote',
                salary_package='$1',
            )

        response = self.client.get(
            reverse('job_seeker_home', args=[self.customer.username])
        )

        self.assertEqual(response.context['jobs'].paginator.count, 12)
        self.assertEqual(len(response.context['jobs']), 10)
        self.assertContains(response, 'Page 1 of 2')
        self.assertContains(response, 'page=2')

    def test_jobseeker_home_lists_searchable_arbeitnow_jobs(self):
        arbeitnow_jobs = [
            {
                'title': 'Cloud Engineer',
                'company_name': 'Example Cloud',
                'description': 'Build cloud systems.',
                'location': 'London',
                'remote': True,
                'url': 'https://arbeitnow.co.uk/jobs/cloud-engineer',
                'tags': ['Infrastructure'],
                'job_types': ['Permanent employment'],
                'posted_at': None,
            },
            {
                'title': 'QA Engineer',
                'company_name': 'Other Company',
                'description': '',
                'location': 'Bristol',
                'remote': False,
                'url': 'https://arbeitnow.co.uk/jobs/qa-engineer',
                'tags': ['Testing'],
                'job_types': ['Full-time'],
                'posted_at': None,
            },
        ]
        with patch(
            'delivery.views.fetch_arbeitnow_jobs',
            return_value=arbeitnow_jobs,
        ):
            response = self.client.get(
                reverse('job_seeker_home', args=[self.customer.username]),
                {'q': 'Cloud'},
            )

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, 'Cloud Engineer')
        self.assertContains(response, 'Apply on Arbeitnow')
        self.assertContains(
            response,
            'href="https://arbeitnow.co.uk/jobs/cloud-engineer"',
        )
        self.assertNotContains(response, 'QA Engineer')

    def test_arbeitnow_failure_is_shown_without_breaking_local_jobs(self):
        with patch(
            'delivery.views.fetch_arbeitnow_jobs',
            side_effect=ArbeitNowAPIError('API unavailable'),
        ):
            response = self.client.get(
                reverse('job_seeker_home', args=[self.customer.username])
            )

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, 'Arbeitnow listings are temporarily unavailable.')
        self.assertContains(response, 'Software Engineer')

    def test_cached_arbeitnow_jobs_are_shown_if_refresh_fails(self):
        cached_job = {
            'title': 'Cached Platform Engineer',
            'company_name': 'Example Ltd',
            'description': 'Build systems.',
            'location': 'Remote',
            'remote': True,
            'url': 'https://arbeitnow.co.uk/jobs/cached-platform-engineer',
            'tags': ['Cloud'],
            'job_types': ['Full-time'],
            'posted_at': None,
        }
        with patch(
            'delivery.views.fetch_arbeitnow_jobs',
            side_effect=ArbeitNowAPIError(
                'upstream unavailable',
                stale_jobs=[cached_job],
            ),
        ):
            response = self.client.get(
                reverse('job_seeker_home', args=[self.customer.username])
            )

        self.assertContains(response, 'Cached Platform Engineer')
        self.assertContains(
            response,
            'Showing cached Arbeitnow listings because current listings could not be refreshed.',
        )

    @patch('delivery.arbeitnow.requests.get')
    def test_arbeitnow_client_normalizes_jobs_and_uses_cache(self, mock_get):
        cache.delete(ARBEITNOW_CACHE_KEY)
        cache.delete(ARBEITNOW_STALE_CACHE_KEY)
        self.addCleanup(cache.delete, ARBEITNOW_CACHE_KEY)
        self.addCleanup(cache.delete, ARBEITNOW_STALE_CACHE_KEY)
        response = Mock()
        response.json.return_value = {
            'data': [{
                'title': 'Platform Engineer',
                'company_name': 'Example Ltd',
                'description': '<p>Build <strong>reliable</strong> systems.</p>',
                'location': 'London',
                'remote': True,
                'url': 'https://arbeitnow.co.uk/jobs/platform-engineer',
                'tags': ['Cloud'],
                'job_types': ['Full-time'],
                'created_at': 1700000000,
            }],
        }
        mock_get.return_value = response

        jobs = fetch_arbeitnow_jobs()
        cached_jobs = fetch_arbeitnow_jobs()

        self.assertEqual(jobs, cached_jobs)
        self.assertEqual(mock_get.call_count, 1)
        mock_get.assert_called_once_with(ARBEITNOW_API_URL, timeout=(3.05, 10))
        self.assertEqual(jobs[0]['title'], 'Platform Engineer')
        self.assertEqual(jobs[0]['description'], 'Build reliable systems.')
        self.assertTrue(jobs[0]['remote'])

    def test_apply_job_reports_existing_application(self):
        AppliedJob.objects.create(customer=self.customer, job=self.job)

        response = self.client.get(
            reverse('apply_job', args=[self.job.id, self.customer.username])
        )

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, 'You have already applied for this job.')
        self.assertEqual(AppliedJob.objects.filter(customer=self.customer, job=self.job).count(), 1)

    def test_jobseeker_home_displays_applied_job_in_green(self):
        AppliedJob.objects.create(customer=self.customer, job=self.job)

        response = self.client.get(
            reverse('job_seeker_home', args=[self.customer.username])
        )

        self.assertContains(response, 'Applied')
        self.assertContains(response, 'badge-applied')

    def test_jobseeker_home_filters_jobs_by_search_fields(self):
        matching_job = self.job
        matching_job.employment_type = 'Full-Time'
        matching_job.save()
        JobNotification.objects.create(
            job_title='Product Designer',
            company_name='Other Corp',
            job_description='Design products.',
            job_role='Designer',
            required_skills='Figma',
            experience_required='3 years',
            job_location='Pune',
            employment_type='Part-Time',
            salary_package='$80,000',
            apply_link='https://example.com/designer',
        )

        response = self.client.get(
            reverse('job_seeker_home', args=[self.customer.username]),
            {
                'q': 'Software',
                'location': 'Remote',
                'skills': 'Python',
                'experience': '2 years',
                'employment_type': 'Full-Time',
            },
        )

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, 'Software Engineer')
        self.assertNotContains(response, 'Product Designer')
        self.assertContains(response, 'value="Software"')
        self.assertContains(response, 'value="Remote"')
        self.assertContains(response, 'Full-Time')

    def test_jobseeker_home_search_matches_company_name(self):
        response = self.client.get(
            reverse('job_seeker_home', args=[self.customer.username]),
            {'q': 'Example Corp'},
        )

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, 'Software Engineer')
        self.assertContains(response, 'value="Example Corp"')

    def test_application_history_renders_applied_jobs(self):
        AppliedJob.objects.create(customer=self.customer, job=self.job)

        response = self.client.get(
            reverse('application_history', args=[self.customer.username])
        )

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, 'Your Submitted Job Applications (1)')
        self.assertContains(response, 'Software Engineer')
        self.assertContains(response, 'Submitted')
