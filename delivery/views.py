import logging
import smtplib
from functools import wraps
from pathlib import Path

from django.conf import settings
from django.contrib.admin.views.decorators import staff_member_required
from django.contrib.auth import authenticate, login, logout
from django.contrib.auth.decorators import login_required
from django.contrib import messages
from django.core.exceptions import PermissionDenied
from django.core.files.base import ContentFile
from django.core.mail import send_mail
from django.core.paginator import Paginator
from django.http import FileResponse, HttpResponse, Http404
from django.db.models import Q
from django.shortcuts import get_object_or_404, redirect, render
from django.views.decorators.http import require_POST
from django.views.csrf import csrf_failure as default_csrf_failure

from .forms import (
    ApplicationForm,
    ApplicationStatusForm,
    CandidateProfileForm,
    JobNotificationForm,
    JobSearchForm,
    SignupForm,
)
from .arbeitnow import ArbeitNowAPIError, fetch_arbeitnow_jobs
from .models import AppliedJob, Customer, JobNotification, SavedJob

logger = logging.getLogger(__name__)


def csrf_failure(request, reason=''):
    if (
        request.method == 'POST'
        and request.resolver_match
        and request.resolver_match.url_name == 'signin'
    ):
        messages.error(
            request,
            'Your sign-in form is out of date. Please try signing in again.',
        )
        return redirect('open_signin')
    return default_csrf_failure(request, reason=reason)


def role_required(role):
    def decorate(view):
        @wraps(view)
        @login_required
        def guarded(request, *args, **kwargs):
            if not Customer.objects.filter(user=request.user, role=role).exists():
                raise PermissionDenied
            return view(request, *args, **kwargs)
        return guarded
    return decorate


def recruiter_or_staff_required(view):
    @wraps(view)
    @login_required
    def guarded(request, *args, **kwargs):
        is_recruiter = Customer.objects.filter(
            user=request.user,
            role=Customer.RECRUITER,
        ).exists()
        if not request.user.is_staff and not is_recruiter:
            raise PermissionDenied
        return view(request, *args, **kwargs)
    return guarded


def _pagination_context(request, queryset):
    page_obj = Paginator(queryset, 10).get_page(request.GET.get('page'))

    def page_url(page_number):
        query = request.GET.copy()
        query['page'] = page_number
        return '?' + query.urlencode()

    return {
        'page_obj': page_obj,
        'previous_page_url': (
            page_url(page_obj.previous_page_number()) if page_obj.has_previous() else None
        ),
        'next_page_url': (
            page_url(page_obj.next_page_number()) if page_obj.has_next() else None
        ),
    }


def _managed_jobs(user):
    jobs = JobNotification.objects.all().order_by('-posted_date', '-pk')
    if user.is_staff:
        return jobs
    customer = get_object_or_404(Customer, user=user, role=Customer.RECRUITER)
    return jobs.filter(posted_by=customer)


# Create your views here.
def index(request):
    return render(request, 'delivery/index.html')

def open_signup(request):
    return render(request, 'delivery/signup.html')


def signup(request):
    if request.method != 'POST':
        return redirect('open_signup')

    form = SignupForm(request.POST)
    if form.is_valid():
        user = form.save()
        login(request, user)
        customer = Customer.objects.get(user=user)
        if customer.role == Customer.RECRUITER_PENDING:
            return redirect('recruiter_pending')
        return redirect('job_seeker_home', username=user.username)
    return render(request, 'delivery/signup.html', {'form': form})


def open_signin(request):
    return render(request, 'delivery/signin.html')


def _customer_for_user(request, username):
    return get_object_or_404(
        Customer,
        user=request.user,
        user__username=username,
    )


def _render_jobseeker_home(request, customer):
    search_form = JobSearchForm(request.GET)
    jobs = JobNotification.objects.all().order_by('-posted_date', '-pk')
    arbeitnow_jobs = []
    arbeitnow_error = ''
    if search_form.is_valid():
        q = search_form.cleaned_data['q']
        location = search_form.cleaned_data['location']
        skills = search_form.cleaned_data['skills']
        experience = search_form.cleaned_data['experience']
        employment_type = search_form.cleaned_data['employment_type']
        if q:
            jobs = jobs.filter(Q(job_title__icontains=q) | Q(company_name__icontains=q))
        if location:
            jobs = jobs.filter(job_location__icontains=location)
        if skills:
            jobs = jobs.filter(required_skills__icontains=skills)
        if experience:
            jobs = jobs.filter(experience_required__icontains=experience)
        if employment_type and employment_type != 'All':
            jobs = jobs.filter(employment_type=employment_type)
        try:
            arbeitnow_jobs = fetch_arbeitnow_jobs()
        except ArbeitNowAPIError as error:
            logger.warning('Arbeitnow listings are unavailable: %s', error)
            if error.stale_jobs is not None:
                arbeitnow_jobs = error.stale_jobs
                arbeitnow_error = (
                    'Showing cached Arbeitnow listings because current listings '
                    'could not be refreshed.'
                )
            else:
                arbeitnow_error = 'Arbeitnow listings are temporarily unavailable.'

        if q:
            arbeitnow_jobs = [
                job for job in arbeitnow_jobs
                if q.casefold() in job['title'].casefold()
                or q.casefold() in job['company_name'].casefold()
            ]
        if location:
            arbeitnow_jobs = [
                job for job in arbeitnow_jobs
                if location.casefold() in job['location'].casefold()
            ]
        if skills:
            arbeitnow_jobs = [
                job for job in arbeitnow_jobs
                if skills.casefold() in ' '.join(job['tags']).casefold()
            ]
        if experience:
            arbeitnow_jobs = [
                job for job in arbeitnow_jobs
                if experience.casefold() in (
                    ' '.join(job['job_types']) + ' ' + job['description']
                ).casefold()
            ]
        if employment_type and employment_type != 'All':
            type_terms = {
                'Full-Time': ('full-time', 'full time', 'permanent'),
                'Part-Time': ('part-time', 'part time'),
                'Internship': ('intern', 'internship'),
            }[employment_type]
            arbeitnow_jobs = [
                job for job in arbeitnow_jobs
                if any(
                    term in ' '.join(job['job_types']).casefold()
                    for term in type_terms
                )
            ]
    else:
        jobs = jobs.none()

    pagination = _pagination_context(request, jobs)
    arbeitnow_pagination = _pagination_context(request, arbeitnow_jobs)
    context = {
        "jobs": pagination['page_obj'],
        "arbeitnow_jobs": arbeitnow_pagination['page_obj'],
        "arbeitnow_error": arbeitnow_error,
        "arbeitnow_previous_page_url": arbeitnow_pagination['previous_page_url'],
        "arbeitnow_next_page_url": arbeitnow_pagination['next_page_url'],
        "username": customer.username,
        "q": request.GET.get('q', ''),
        "location": request.GET.get('location', ''),
        "skills": request.GET.get('skills', ''),
        "experience": request.GET.get('experience', ''),
        "employment_type": request.GET.get('employment_type', 'All'),
        "search_form": search_form,
        "saved_job_ids": set(
            SavedJob.objects.filter(customer=customer).values_list('job_id', flat=True)
        ),
        "applied_job_ids": set(
            AppliedJob.objects.filter(customer=customer).values_list('job_id', flat=True)
        ),
    }
    context.update(pagination)
    return render(request, 'delivery/jobseeker_home.html', context)


@role_required(Customer.CANDIDATE)
def jobseeker_home(request, username):
    customer = _customer_for_user(request, username)
    return _render_jobseeker_home(request, customer)


def signin(request):
    if request.method != 'POST':
        return render(request, 'delivery/signin.html')

    user = authenticate(
        request,
        username=request.POST.get('username'),
        password=request.POST.get('password'),
    )
    if user is None:
        return render(request, 'delivery/signin.html', {
            'error': 'Invalid username or password.',
        })

    login(request, user)
    if user.is_staff:
        return redirect('admin_home')

    customer = Customer.objects.filter(user=user).first()
    if customer is None:
        logout(request)
        return render(request, 'delivery/signin.html', {
            'error': 'This account does not have a job seeker profile.',
        })
    if customer.role == Customer.RECRUITER_PENDING:
        return redirect('recruiter_pending')
    if customer.role == Customer.RECRUITER:
        return redirect('show_job')
    return redirect('job_seeker_home', username=customer.username)


@login_required
def signout(request):
    logout(request)
    return redirect('open_signin')


@recruiter_or_staff_required
def open_add_job(request):
    # A draft written by the AI assistant is held in the session and pre-fills the
    # normal form once. The recruiter still reviews and submits it.
    initial = request.session.pop('ai_job_draft', None) if request.GET.get('ai_draft') else None
    return render(request, 'delivery/add_job.html', {'form': JobNotificationForm(initial=initial)})


@recruiter_or_staff_required
def add_job(request):
    if request.method != 'POST':
        return redirect('open_add_job')

    form = JobNotificationForm(request.POST)
    if form.is_valid():
        job = form.save(commit=False)
        job.posted_by = Customer.objects.filter(user=request.user).first()
        job.save()
        messages.success(request, 'Job posted successfully.')
        return redirect('show_job')
    return render(request, 'delivery/add_job.html', {'form': form})


@staff_member_required(login_url='open_signin')
def admin_home(request):
    return render(request, 'delivery/admin_home.html', {
        'pending_recruiter_count': Customer.objects.filter(
            role=Customer.RECRUITER_PENDING,
        ).count(),
    })


@role_required(Customer.RECRUITER_PENDING)
def recruiter_pending(request):
    return render(request, 'delivery/recruiter_pending.html')


@staff_member_required(login_url='open_signin')
def recruiter_requests(request):
    requests = Customer.objects.filter(
        role=Customer.RECRUITER_PENDING,
    ).select_related('user').order_by('user__username')
    pagination = _pagination_context(request, requests)
    context = {'requests': pagination['page_obj']}
    context.update(pagination)
    return render(request, 'delivery/recruiter_requests.html', context)


@staff_member_required(login_url='open_signin')
@require_POST
def approve_recruiter(request, customer_id):
    customer = get_object_or_404(
        Customer,
        pk=customer_id,
        role=Customer.RECRUITER_PENDING,
    )
    customer.role = Customer.RECRUITER
    customer.save(update_fields=['role'])
    messages.success(request, f'{customer.username} is now an approved recruiter.')
    return redirect('recruiter_requests')


@staff_member_required(login_url='open_signin')
@require_POST
def reject_recruiter(request, customer_id):
    customer = get_object_or_404(
        Customer,
        pk=customer_id,
        role=Customer.RECRUITER_PENDING,
    )
    customer.role = Customer.CANDIDATE
    customer.save(update_fields=['role'])
    messages.info(request, f'{customer.username} remains a candidate.')
    return redirect('recruiter_requests')


@staff_member_required(login_url='open_signin')
def candidate_applications(request):
    applications = AppliedJob.objects.select_related(
        'customer__user',
        'job',
    ).order_by('-applied_at')
    pagination = _pagination_context(request, applications)
    context = {'applications': pagination['page_obj']}
    context.update(pagination)
    return render(request, 'delivery/candidate_applications.html', context)


@recruiter_or_staff_required
def show_job(request):
    jobs = _managed_jobs(request.user).select_related('posted_by__user').order_by('-posted_date')
    pagination = _pagination_context(request, jobs)
    context = {
        'jobList': pagination['page_obj'],
        'is_recruiter': not request.user.is_staff,
    }
    context.update(pagination)
    return render(request, 'delivery/show_job.html', context)


@recruiter_or_staff_required
def open_update_job(request, job_id):
    job = get_object_or_404(_managed_jobs(request.user), id=job_id)
    return render(request, 'delivery/update_job.html', {
        'job': job,
        'form': JobNotificationForm(instance=job),
    })


@recruiter_or_staff_required
def update_job(request, job_id):
    job = get_object_or_404(_managed_jobs(request.user), id=job_id)
    form = JobNotificationForm(
        request.POST if request.method == 'POST' else None,
        instance=job,
    )
    if request.method == 'POST' and form.is_valid():
        form.save()
        messages.success(request, 'Job updated successfully.')
        return redirect('show_job')
    return render(request, 'delivery/update_job.html', {'job': job, 'form': form})


@recruiter_or_staff_required
@require_POST
def delete_job(request, job_id):
    job = get_object_or_404(_managed_jobs(request.user), id=job_id)
    job.delete()
    messages.success(request, 'Job deleted successfully.')
    return redirect('show_job')


@recruiter_or_staff_required
def open_manage_openings(request, job_id=None, restaurant_id=None):
    job = get_object_or_404(
        _managed_jobs(request.user),
        id=job_id or restaurant_id,
    )
    return redirect('recruiter_applications', job_id=job.id)


@recruiter_or_staff_required
def recruiter_applications(request, job_id):
    job = get_object_or_404(_managed_jobs(request.user), id=job_id)
    applications = AppliedJob.objects.filter(job=job).select_related(
        'customer__user',
        'job',
    ).order_by('-applied_at')
    pagination = _pagination_context(request, applications)
    page_applications = pagination['page_obj']
    for application in page_applications:
        application.status_form = ApplicationStatusForm(instance=application)
    context = {
        'job': job,
        'applications': page_applications,
    }
    context.update(pagination)
    return render(request, 'delivery/recruiter_applications.html', context)


@recruiter_or_staff_required
@require_POST
def update_application_status(request, application_id):
    application = get_object_or_404(
        AppliedJob.objects.filter(job__in=_managed_jobs(request.user)),
        pk=application_id,
    )
    previous_status = application.status
    form = ApplicationStatusForm(request.POST, instance=application)
    if form.is_valid():
        form.save()
        if application.status != previous_status:
            recipient = application.customer.user.email
            if not recipient:
                messages.warning(
                    request,
                    'Status updated, but the candidate has no email address to notify.',
                )
            else:
                try:
                    sent_count = send_mail(
                        subject='Jobify application status update',
                        message=(
                            f'Hello {application.customer.username},\n\n'
                            f'Your application for {application.job.job_title} at '
                            f'{application.job.company_name} has been updated from '
                            f'{previous_status} to {application.status}.\n'
                        ),
                        from_email=settings.DEFAULT_FROM_EMAIL,
                        recipient_list=[recipient],
                        fail_silently=False,
                    )
                except (OSError, smtplib.SMTPException):
                    logger.exception(
                        'Could not email candidate %s about application %s status change',
                        application.customer_id,
                        application.pk,
                    )
                    messages.error(
                        request,
                        'Status was updated, but the email notification could not be sent.',
                    )
                else:
                    if sent_count == 1:
                        messages.success(
                            request,
                            'Application status updated and candidate notified.',
                        )
                    else:
                        logger.error(
                            'Email backend accepted no message for application %s status change',
                            application.pk,
                        )
                        messages.error(
                            request,
                            'Status was updated, but the email backend did not accept the notification.',
                        )
        else:
            messages.success(request, 'Application status is unchanged.')
    else:
        for error_list in form.errors.values():
            for error in error_list:
                messages.error(request, error)
    return redirect('recruiter_applications', job_id=application.job_id)


@login_required
def resume_download(request, application_id):
    application = get_object_or_404(
        AppliedJob.objects.select_related('customer__user', 'job__posted_by'),
        pk=application_id,
    )
    customer = Customer.objects.filter(user=request.user).first()
    is_candidate_owner = application.customer.user_id == request.user.id
    is_job_recruiter = (
        customer is not None
        and customer.role == Customer.RECRUITER
        and application.job.posted_by_id == customer.id
    )
    if not (request.user.is_staff or is_candidate_owner or is_job_recruiter):
        raise PermissionDenied
    if not application.resume:
        raise Http404('No resume was attached to this application.')
    if not application.resume.storage.exists(application.resume.name):
        raise Http404('The resume file is not available.')
    return FileResponse(
        application.resume.open('rb'),
        as_attachment=True,
        filename=Path(application.resume.name).name,
    )


@role_required(Customer.CANDIDATE)
def candidate_profile(request, username):
    customer = _customer_for_user(request, username)
    form = CandidateProfileForm(
        request.POST if request.method == 'POST' else None,
        request.FILES if request.method == 'POST' else None,
        instance=customer,
    )
    if request.method == 'POST' and form.is_valid():
        old_resume_name = customer.resume.name
        old_resume_storage = customer.resume.storage
        customer = form.save()
        if old_resume_name and customer.resume.name != old_resume_name:
            old_resume_storage.delete(old_resume_name)
        messages.success(request, 'Your candidate profile was updated.')
        return redirect('candidate_profile', username=username)
    return render(request, 'delivery/candidate_profile.html', {
        'form': form,
        'username': username,
        'has_resume': bool(customer.resume),
    })


@role_required(Customer.CANDIDATE)
def candidate_resume_download(request, username):
    customer = _customer_for_user(request, username)
    if not customer.resume:
        raise Http404('No resume is saved in this profile.')
    if not customer.resume.storage.exists(customer.resume.name):
        raise Http404('The resume file is not available.')
    return FileResponse(
        customer.resume.open('rb'),
        as_attachment=True,
        filename=Path(customer.resume.name).name,
    )


@role_required(Customer.CANDIDATE)
def job_details(request, job_id, username):
    """View job details for a specific job."""
    job = get_object_or_404(JobNotification, id=job_id)
    customer = _customer_for_user(request, username)
    return render(request, 'delivery/view_details.html', {
        'job': job,
        'username': username,
        'is_applied': AppliedJob.objects.filter(customer=customer, job=job).exists(),
        'is_saved': SavedJob.objects.filter(customer=customer, job=job).exists(),
    })      


@role_required(Customer.CANDIDATE)
@require_POST
def save_job(request, job_id, username):
    customer = _customer_for_user(request, username)
    job = get_object_or_404(JobNotification, id=job_id)
    SavedJob.objects.get_or_create(customer=customer, job=job)
    return redirect('job_details', job_id=job.id, username=username)


@role_required(Customer.CANDIDATE)
@require_POST
def remove_saved_job(request, job_id, username):
    customer = _customer_for_user(request, username)
    job = get_object_or_404(JobNotification, id=job_id)
    SavedJob.objects.filter(customer=customer, job=job).delete()
    return redirect('saved_jobs', username=username)


@role_required(Customer.CANDIDATE)
def saved_jobs(request, username):
    customer = _customer_for_user(request, username)
    saved_job_list = SavedJob.objects.filter(customer=customer).select_related('job').order_by('-saved_at')
    pagination = _pagination_context(request, saved_job_list)
    context = {
        'saved_jobs': pagination['page_obj'],
        'username': username,
    }
    context.update(pagination)
    return render(request, 'delivery/saved_jobs.html', context)


@role_required(Customer.CANDIDATE)
def apply_job(request, job_id, username):
    customer = _customer_for_user(request, username)
    job = get_object_or_404(JobNotification, id=job_id)
    if not job.accepts_applications:
        messages.error(request, 'Applications are closed for this job.')
        return redirect('job_details', job_id=job.id, username=username)
    if AppliedJob.objects.filter(customer=customer, job=job).exists():
        return HttpResponse("You have already applied for this job.")

    form = ApplicationForm(
        request.POST if request.method == 'POST' else None,
        request.FILES if request.method == 'POST' else None,
    )
    if request.method == 'POST' and form.is_valid():
        application = form.save(commit=False)
        application.customer = customer
        application.job = job
        used_profile_resume = not application.resume and bool(customer.resume)
        if used_profile_resume:
            customer.resume.open('rb')
            try:
                application.resume.save(
                    Path(customer.resume.name).name,
                    ContentFile(customer.resume.read()),
                    save=False,
                )
            finally:
                customer.resume.close()
        application.save()
        if used_profile_resume:
            messages.success(
                request,
                'Your application was submitted using your saved profile resume.',
            )
        else:
            messages.success(request, 'Your application was submitted.')
        return redirect('application_history', username=username)
    return render(request, 'delivery/apply_job.html', {
        'form': form,
        'job': job,
        'username': username,
        'has_profile_resume': bool(customer.resume),
    })


@role_required(Customer.CANDIDATE)
def application_history(request, username):
    customer = _customer_for_user(request, username)
    applied_jobs = AppliedJob.objects.filter(
        customer=customer,
    ).select_related('job').order_by('-applied_at')
    pagination = _pagination_context(request, applied_jobs)
    context = {
        'applied_jobs': pagination['page_obj'],
        'username': username,
    }
    context.update(pagination)
    return render(request, 'delivery/application.html', context)