from pathlib import Path
from zipfile import BadZipFile, ZipFile

from django import forms
from django.contrib.auth import get_user_model
from django.contrib.auth.forms import UserCreationForm
from django.db import transaction
from django.core.exceptions import ValidationError

from .models import AppliedJob, Customer, JobNotification


class SignupForm(UserCreationForm):
    email = forms.EmailField()
    mobile = forms.CharField(max_length=10)
    address = forms.CharField(max_length=250, widget=forms.Textarea)
    company_legal_name = forms.CharField(max_length=200, required=False)
    company_website = forms.URLField(max_length=500, required=False)
    company_registration_number = forms.CharField(max_length=100, required=False)
    business_email = forms.EmailField(required=False)
    role = forms.ChoiceField(choices=(
        (Customer.CANDIDATE, 'Candidate'),
        ('recruiter', 'Recruiter (requires approval)'),
    ))

    def clean(self):
        cleaned_data = super().clean()
        if cleaned_data.get('role') == 'recruiter':
            for field_name in (
                'company_legal_name',
                'company_website',
                'company_registration_number',
                'business_email',
            ):
                if not cleaned_data.get(field_name):
                    self.add_error(field_name, 'This field is required for recruiter verification.')
        return cleaned_data

    class Meta:
        model = get_user_model()
        fields = ('username', 'email')

    def save(self, commit=True):
        user = super().save(commit=False)
        user.email = self.cleaned_data['email']
        if commit:
            with transaction.atomic():
                user.save()
                Customer.objects.create(
                    user=user,
                    mobile=self.cleaned_data['mobile'],
                    address=self.cleaned_data['address'],
                    role=(
                        Customer.RECRUITER_PENDING
                        if self.cleaned_data['role'] == 'recruiter'
                        else Customer.CANDIDATE
                    ),
                    company_legal_name=self.cleaned_data.get('company_legal_name', ''),
                    company_website=self.cleaned_data.get('company_website', ''),
                    company_registration_number=self.cleaned_data.get(
                        'company_registration_number',
                        '',
                    ),
                    business_email=self.cleaned_data.get('business_email', ''),
                )
        return user


class JobNotificationForm(forms.ModelForm):
    class Meta:
        model = JobNotification
        exclude = ('posted_by', 'posted_date')
        widgets = {
            'application_deadline': forms.DateInput(attrs={'type': 'date'}),
            'job_description': forms.Textarea(attrs={'rows': 5}),
            'number_of_openings': forms.NumberInput(attrs={'min': 1}),
        }


class JobSearchForm(forms.Form):
    q = forms.CharField(max_length=200, required=False, label='Search title or company')
    location = forms.CharField(max_length=150, required=False)
    skills = forms.CharField(max_length=300, required=False)
    experience = forms.CharField(max_length=100, required=False)
    employment_type = forms.ChoiceField(
        choices=(('All', 'All'),) + JobNotification.EMPLOYMENT_TYPES,
        required=False,
        initial='All',
    )


MAX_RESUME_SIZE = 5 * 1024 * 1024


def validate_resume_file(upload):
    if upload.size > MAX_RESUME_SIZE:
        raise ValidationError('Resume files must be 5 MB or smaller.')

    extension = Path(upload.name).suffix.lower()
    if extension not in {'.pdf', '.docx'}:
        raise ValidationError('Upload a PDF or DOCX resume.')

    upload.seek(0)
    try:
        if extension == '.pdf':
            if not upload.read(5).startswith(b'%PDF-'):
                raise ValidationError('The uploaded file is not a valid PDF.')
        else:
            try:
                with ZipFile(upload) as document:
                    entries = set(document.namelist())
            except BadZipFile as error:
                raise ValidationError('The uploaded file is not a valid DOCX.') from error
            if not {'[Content_Types].xml', 'word/document.xml'}.issubset(entries):
                raise ValidationError('The uploaded file is not a valid DOCX.')
    finally:
        upload.seek(0)


class CandidateProfileForm(forms.ModelForm):
    resume = forms.FileField(
        required=False,
        validators=[validate_resume_file],
        help_text='Optional PDF or DOCX file, maximum 5 MB.',
        widget=forms.FileInput(attrs={
            'accept': '.pdf,.docx,application/pdf,application/vnd.openxmlformats-officedocument.wordprocessingml.document',
        }),
    )

    class Meta:
        model = Customer
        fields = (
            'mobile',
            'address',
            'professional_title',
            'professional_summary',
            'skills',
            'experience',
            'portfolio_url',
            'resume',
        )
        widgets = {
            'address': forms.Textarea(attrs={'rows': 3}),
            'professional_summary': forms.Textarea(attrs={'rows': 4}),
            'experience': forms.Textarea(attrs={'rows': 4}),
        }


class ApplicationForm(forms.ModelForm):
    resume = forms.FileField(
        required=False,
        validators=[validate_resume_file],
        help_text='Optional PDF or DOCX file, maximum 5 MB.',
        widget=forms.ClearableFileInput(attrs={
            'accept': '.pdf,.docx,application/pdf,application/vnd.openxmlformats-officedocument.wordprocessingml.document',
        }),
    )

    class Meta:
        model = AppliedJob
        fields = ('resume',)


class ApplicationStatusForm(forms.ModelForm):
    class Meta:
        model = AppliedJob
        fields = ('status',)
