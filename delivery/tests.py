from django.contrib.auth import get_user_model
from django.test import TestCase
from django.urls import reverse

from .models import AppliedJob, Customer, JobNotification, SavedJob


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

    def test_signup_hashes_password_and_starts_a_session(self):
        self.client.logout()
        response = self.client.post(reverse('signup'), {
            'username': 'NewCandidate',
            'password1': 'Blue-Comet!47-Maple',
            'password2': 'Blue-Comet!47-Maple',
            'email': 'new@example.com',
            'mobile': '1234567890',
            'address': 'New address',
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
        self.assertTrue(Customer.objects.filter(user=user).exists())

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
        response = self.client.get(
            reverse('apply_job', args=[self.job.id, self.customer.username])
        )

        self.assertRedirects(
            response,
            reverse('job_seeker_home', args=[self.customer.username]),
        )
        self.assertTrue(AppliedJob.objects.filter(customer=self.customer, job=self.job).exists())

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
        self.assertContains(response, 'background: #e3f3ea; color: #1b5e3c;')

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
