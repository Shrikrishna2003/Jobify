from django.contrib.admin.views.decorators import staff_member_required
from django.contrib.auth import authenticate, login, logout
from django.contrib.auth.decorators import login_required
from django.http import HttpResponse
from django.db.models import Q
from django.shortcuts import get_object_or_404, redirect, render
from django.views.decorators.http import require_POST

from .forms import SignupForm
from .models import AppliedJob, Customer, JobNotification, SavedJob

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
    q = request.GET.get('q', '').strip()
    location = request.GET.get('location', '').strip()
    skills = request.GET.get('skills', '').strip()
    experience = request.GET.get('experience', '').strip()
    employment_type = request.GET.get('employment_type', 'All')

    jobs = JobNotification.objects.all()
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

    return render(request, 'delivery/jobseeker_home.html', {
        "jobs": jobs,
        "username": customer.username,
        "q": q,
        "location": location,
        "skills": skills,
        "experience": experience,
        "employment_type": employment_type,
        "saved_job_ids": set(
            SavedJob.objects.filter(customer=customer).values_list('job_id', flat=True)
        ),
        "applied_job_ids": set(
            AppliedJob.objects.filter(customer=customer).values_list('job_id', flat=True)
        ),
    })


@login_required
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
    return redirect('job_seeker_home', username=customer.username)


@login_required
def signout(request):
    logout(request)
    return redirect('open_signin')


@staff_member_required(login_url='open_signin')
def open_add_job(request):
    return render(request, 'delivery/add_job.html')


@staff_member_required(login_url='open_signin')
def add_job(request):
    if request.method == 'POST':
        job_title = request.POST.get('job_title')
        company_name = request.POST.get('company_name')
        job_description = request.POST.get('job_description')
        job_role = request.POST.get('job_role')
        required_skills = request.POST.get('required_skills')
        experience_required = request.POST.get('experience_required')
        job_location = request.POST.get('job_location')
        employment_type = request.POST.get('employment_type')
        salary_package = request.POST.get('salary_package')
        number_of_openings = request.POST.get('number_of_openings')
        application_deadline = request.POST.get('application_deadline')
        apply_link = request.POST.get('apply_link')

        try:
            JobNotification.objects.get(company_name=company_name)
            return HttpResponse("Duplicate company name!")
        except JobNotification.DoesNotExist:
            # Create a new JobNotification instance
            job_notification = JobNotification.objects.create(
                job_title=job_title,
                company_name=company_name,
                job_description=job_description,
                job_role=job_role,
                required_skills=required_skills,
                experience_required=experience_required,
                job_location=job_location,
                employment_type=employment_type,
                salary_package=salary_package,
                number_of_openings=number_of_openings,
                application_deadline=application_deadline,
                apply_link=apply_link
            )
            return HttpResponse("Job notification added successfully!")
    return render(request, 'delivery/add_job.html')

@staff_member_required(login_url='open_signin')
def admin_home(request):
    return render(request, 'delivery/admin_home.html')


@staff_member_required(login_url='open_signin')
def candidate_applications(request):
    applications = AppliedJob.objects.select_related('customer', 'job').order_by('-applied_at')
    return render(request, 'delivery/candidate_applications.html', {
        'applications': applications,
    })


@staff_member_required(login_url='open_signin')
def show_job(request):
    jobs = JobNotification.objects.all()
    return render(request, 'delivery/show_job.html', { 'jobList': jobs})


@staff_member_required(login_url='open_signin')
def open_update_job(request, job_id):
    try:
        job = JobNotification.objects.get(id=job_id)
        return render(request, 'delivery/update_job.html', {'job': job})
    except JobNotification.DoesNotExist:
        return HttpResponse("Job not found.")

@staff_member_required(login_url='open_signin')
def update_job(request, job_id):
    try:
        job = JobNotification.objects.get(id=job_id)
        if request.method == 'POST':
            job.job_title = request.POST.get('job_title')
            job.company_name = request.POST.get('company_name')
            job.job_description = request.POST.get('job_description')
            job.job_role = request.POST.get('job_role')
            job.required_skills = request.POST.get('required_skills')
            job.experience_required = request.POST.get('experience_required')
            job.job_location = request.POST.get('job_location')
            job.employment_type = request.POST.get('employment_type')
            job.salary_package = request.POST.get('salary_package')
            job.number_of_openings = request.POST.get('number_of_openings')
            job.application_deadline = request.POST.get('application_deadline')
            job.job_status = request.POST.get('job_status')      # added
            job.apply_link = request.POST.get('apply_link')
            job.company_logo = request.POST.get('company_logo')  # added

            # Save the updated job notification
            job.save()
            return render(request, 'delivery/show_job.html', {'jobList': JobNotification.objects.all()})
    except JobNotification.DoesNotExist:
        return HttpResponse("Job not found.")

@staff_member_required(login_url='open_signin')
def delete_job(request, job_id):
    try:
        job = JobNotification.objects.get(id=job_id)
        job.delete()
        return redirect('show_job')
    except JobNotification.DoesNotExist:
        return HttpResponse("Job not found.")

@staff_member_required(login_url='open_signin')
def open_manage_openings(request, job_id=None, restaurant_id=None):
    """Manage specific openings, candidate applications, or sub-roles."""
    jid = job_id or restaurant_id
    job = get_object_or_404(JobNotification, id=jid)

    applications = []
    item_list = []

    return render(request, 'delivery/manage_openings.html', {
        'job': job,
        'restaurant': job,
        'itemList': item_list,
        'applications': applications,
    })

@login_required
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


@login_required
@require_POST
def save_job(request, job_id, username):
    customer = _customer_for_user(request, username)
    job = get_object_or_404(JobNotification, id=job_id)
    SavedJob.objects.get_or_create(customer=customer, job=job)
    return redirect('job_details', job_id=job.id, username=username)


@login_required
@require_POST
def remove_saved_job(request, job_id, username):
    customer = _customer_for_user(request, username)
    job = get_object_or_404(JobNotification, id=job_id)
    SavedJob.objects.filter(customer=customer, job=job).delete()
    return redirect('saved_jobs', username=username)


@login_required
def saved_jobs(request, username):
    customer = _customer_for_user(request, username)
    saved_job_list = SavedJob.objects.filter(customer=customer).select_related('job')
    return render(request, 'delivery/saved_jobs.html', {
        'saved_jobs': saved_job_list,
        'username': username,
    })

@login_required
def apply_job(request, job_id, username):
    customer = _customer_for_user(request, username)
    job = get_object_or_404(JobNotification, id=job_id)

    # Check if the job has already been applied for by the customer
    _, created = AppliedJob.objects.get_or_create(customer=customer, job=job)
    if not created:
        return HttpResponse("You have already applied for this job.")

    return redirect('job_seeker_home', username=username)

@login_required
def application_history(request, username):
    customer = _customer_for_user(request, username)
    applied_jobs = AppliedJob.objects.filter(customer=customer).select_related('job')
    return render(request, 'delivery/application.html', {
        'applied_jobs': applied_jobs,
        'username': username,
    })