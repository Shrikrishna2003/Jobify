from functools import wraps
from pathlib import Path

from django.contrib.admin.views.decorators import staff_member_required
from django.contrib.auth import authenticate, login, logout
from django.contrib.auth.decorators import login_required
from django.contrib import messages
from django.core.exceptions import PermissionDenied
from django.core.paginator import Paginator
from django.http import FileResponse, HttpResponse, Http404
from django.db.models import Q
from django.shortcuts import get_object_or_404, redirect, render
from django.views.decorators.http import require_POST

from .forms import (
    ApplicationForm,
    ApplicationStatusForm,
    JobNotificationForm,
    JobSearchForm,
    SignupForm,
)
from .models import AppliedJob, Customer, JobNotification, SavedJob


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
    else:
        jobs = jobs.none()

    pagination = _pagination_context(request, jobs)
    context = {
        "jobs": pagination['page_obj'],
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
    return render(request, 'delivery/add_job.html', {'form': JobNotificationForm()})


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
    form = ApplicationStatusForm(request.POST, instance=application)
    if form.is_valid():
        form.save()
        messages.success(request, 'Application status updated.')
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
    job = get_object_or_404(JobNotification, id=job_id, job_status='Active')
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
        application.save()
        messages.success(request, 'Your application was submitted.')
        return redirect('application_history', username=username)
    return render(request, 'delivery/apply_job.html', {
        'form': form,
        'job': job,
        'username': username,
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