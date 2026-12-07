from django.db import models
from django.conf import settings
from django.core.validators import MinValueValidator
from django.utils import timezone

# Create your models here.
class Customer(models.Model):
    CANDIDATE = 'candidate'
    RECRUITER_PENDING = 'recruiter_pending'
    RECRUITER = 'recruiter'
    ROLE_CHOICES = (
        (CANDIDATE, 'Candidate'),
        (RECRUITER_PENDING, 'Recruiter request pending'),
        (RECRUITER, 'Recruiter'),
    )

    user = models.OneToOneField(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name='customer',
    )
    mobile = models.CharField(max_length=10)
    address = models.CharField(max_length=250)
    role = models.CharField(max_length=20, choices=ROLE_CHOICES, default=CANDIDATE)
    company_legal_name = models.CharField(max_length=200, blank=True)
    company_website = models.URLField(max_length=500, blank=True)
    company_registration_number = models.CharField(max_length=100, blank=True)
    business_email = models.EmailField(blank=True)
    professional_title = models.CharField(max_length=120, blank=True)
    professional_summary = models.TextField(blank=True)
    skills = models.CharField(max_length=300, blank=True)
    experience = models.TextField(blank=True)
    portfolio_url = models.URLField(max_length=500, blank=True)
    resume = models.FileField(upload_to='candidate-resumes/%Y/%m/', blank=True)

    @property
    def username(self):
        return self.user.get_username()

    @property
    def email(self):
        return self.user.email

    def __str__(self):
        return self.username


class JobNotification(models.Model):
    EMPLOYMENT_TYPES = (
        ('Full-Time', 'Full-Time'),
        ('Part-Time', 'Part-Time'),
        ('Internship', 'Internship'),
    )
    STATUS_CHOICES = (
        ('Active', 'Active'),
        ('Closed', 'Closed'),
    )
    job_title = models.CharField(max_length=200)
    company_name = models.CharField(max_length=200)
    job_description = models.TextField()
    job_role = models.CharField(max_length=150)
    required_skills = models.CharField(max_length=300)
    experience_required = models.CharField(max_length=100)
    job_location = models.CharField(max_length=150)
    employment_type = models.CharField(max_length=50, choices=EMPLOYMENT_TYPES, default='Full-Time')
    salary_package = models.CharField(max_length=100)
    number_of_openings = models.PositiveIntegerField(
        default=1,
        validators=[MinValueValidator(1)],
    )
    application_deadline = models.DateField(null=True, blank=True)
    apply_link = models.URLField(max_length=500, blank=True, default='')
    posted_date = models.DateTimeField(auto_now_add=True)
    job_status = models.CharField(max_length=20, choices=STATUS_CHOICES, default='Active')
    company_logo = models.URLField(max_length=500, blank=True, default='https://images.unsplash.com/photo-1560179707-f14e90ef3623')
    posted_by = models.ForeignKey(Customer, on_delete=models.SET_NULL, null=True, blank=True)

    @property
    def accepts_applications(self):
        return (
            self.job_status == 'Active'
            and (
                self.application_deadline is None
                or self.application_deadline >= timezone.localdate()
            )
        )

    @property
    def effective_status(self):
        return 'Active' if self.accepts_applications else 'Closed'


class SavedJob(models.Model):
    customer = models.ForeignKey(Customer, on_delete=models.CASCADE, related_name='saved_jobs')
    job = models.ForeignKey(JobNotification, on_delete=models.CASCADE, related_name='saved_by')
    saved_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        constraints = [
            models.UniqueConstraint(fields=('customer', 'job'), name='unique_saved_job_per_customer'),
        ]

    def __str__(self):
        return f"{self.customer} saved {self.job.job_title}"


class AppliedJob(models.Model):
    STATUS_CHOICES = (
        ('Submitted', 'Submitted'),
        ('Shortlisted', 'Shortlisted'),
        ('Rejected', 'Rejected'),
    )

    customer = models.ForeignKey(
        Customer,
        on_delete=models.CASCADE,
        related_name='applied_jobs',
    )
    job = models.ForeignKey(JobNotification, on_delete=models.CASCADE)
    applied_at = models.DateTimeField(auto_now_add=True)
    status = models.CharField(max_length=20, choices=STATUS_CHOICES, default='Submitted')
    resume = models.FileField(upload_to='resumes/%Y/%m/', blank=True)

    class Meta:
        constraints = [
            models.UniqueConstraint(fields=('customer', 'job'), name='unique_application_per_customer'),
        ]

    def __str__(self):
        return f"{self.customer} applied for {self.job.job_title}"


# Model alias
Job = JobNotification