from django.test import TestCase
from django.urls import reverse

from .models import AppliedJob, Customer, JobNotification, SavedJob


class JobDetailsViewTests(TestCase):
    def setUp(self):
        self.customer = Customer.objects.create(
            username='Krish',
            password='secret',
            email='krish@example.com',
            mobile='1234567890',
            address='Example address',
        )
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

    def test_signin_renders_save_action(self):
        response = self.client.post('/signin', {
            'username': 'Krish',
            'password': 'secret',
        })

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, 'Save Job')
        self.assertContains(response, 'Apply Now')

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

    def test_application_history_renders_applied_jobs(self):
        AppliedJob.objects.create(customer=self.customer, job=self.job)

        response = self.client.get(
            reverse('application_history', args=[self.customer.username])
        )

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, 'Your Submitted Job Applications (1)')
        self.assertContains(response, 'Software Engineer')
        self.assertContains(response, 'Submitted')
