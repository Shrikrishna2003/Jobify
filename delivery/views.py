from django.http import HttpResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.views.decorators.http import require_POST
from .models import AppliedJob, Customer, JobNotification, SavedJob

# Create your views here.
def index(request):
    return render(request, 'delivery/index.html')

def open_signup(request):
    return render(request, 'delivery/signup.html')

def signup(request):
    if request.method == 'POST':
        username = request.POST.get('username')
        password = request.POST.get('password')
        email = request.POST.get('email')
        mobile = request.POST.get('mobile')
        address = request.POST.get('address')
        try:
            Customer.objects.get(username = username)
            return HttpResponse("Duplicate username!")
        except:
            Customer.objects.create(
                username = username,
                password = password,
                email = email,
                mobile = mobile,
                address = address
        )
        return render(request, 'delivery/signin.html')
    
def open_signin(request):
    return render(request, 'delivery/signin.html')


def _render_jobseeker_home(request, customer):
    return render(request, 'delivery/jobseeker_home.html', {
        "jobs": JobNotification.objects.all(),
        "username": customer.username,
        "saved_job_ids": set(
            SavedJob.objects.filter(customer=customer).values_list('job_id', flat=True)
        ),
        "applied_job_ids": set(
            AppliedJob.objects.filter(customer=customer).values_list('job_id', flat=True)
        ),
    })


def jobseeker_home(request, username):
    customer = get_object_or_404(Customer, username=username)
    return _render_jobseeker_home(request, customer)


def signin(request):
    if request.method == 'POST':
        username = request.POST.get('username')
        password = request.POST.get('password')
        try:
            customer = Customer.objects.get(username=username, password=password)
            if username.lower() == 'admin':
                #return HttpResponse("ADMIN LOGIN SUCCESSFUL")
                return render(request, 'delivery/admin_home.html')
            else:
                #return HttpResponse("Job Seeker Login Successful")
                return _render_jobseeker_home(request, customer)

        except Customer.DoesNotExist:
            return HttpResponse("Please signup before signin")

def signout(request):
    request.session.flush()
    return redirect('open_signin')

def open_add_job(request):
    return render(request, 'delivery/add_job.html')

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

def admin_home(request):
    return render(request, 'delivery/admin_home.html')

def show_job(request):
    jobs = JobNotification.objects.all()
    return render(request, 'delivery/show_job.html', { 'jobList': jobs})

def open_update_job(request, job_id):
    try:
        job = JobNotification.objects.get(id=job_id)
        return render(request, 'delivery/update_job.html', {'job': job})
    except JobNotification.DoesNotExist:
        return HttpResponse("Job not found.")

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

def delete_job(request, job_id):
    try:
        job = JobNotification.objects.get(id=job_id)
        job.delete()
        return redirect('show_job')
    except JobNotification.DoesNotExist:
        return HttpResponse("Job not found.")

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

def job_details(request, job_id, username):
    """View job details for a specific job."""
    job = get_object_or_404(JobNotification, id=job_id)
    customer = get_object_or_404(Customer, username=username)
    return render(request, 'delivery/view_details.html', {
        'job': job,
        'username': username,
        'is_applied': AppliedJob.objects.filter(customer=customer, job=job).exists(),
        'is_saved': SavedJob.objects.filter(customer=customer, job=job).exists(),
    })      


@require_POST
def save_job(request, job_id, username):
    customer = get_object_or_404(Customer, username=username)
    job = get_object_or_404(JobNotification, id=job_id)
    SavedJob.objects.get_or_create(customer=customer, job=job)
    return redirect('job_details', job_id=job.id, username=username)


@require_POST
def remove_saved_job(request, job_id, username):
    customer = get_object_or_404(Customer, username=username)
    job = get_object_or_404(JobNotification, id=job_id)
    SavedJob.objects.filter(customer=customer, job=job).delete()
    return redirect('saved_jobs', username=username)


def saved_jobs(request, username):
    customer = get_object_or_404(Customer, username=username)
    saved_job_list = SavedJob.objects.filter(customer=customer).select_related('job')
    return render(request, 'delivery/saved_jobs.html', {
        'saved_jobs': saved_job_list,
        'username': username,
    })

def apply_job(request, job_id, username):
    customer = get_object_or_404(Customer, username=username)
    job = get_object_or_404(JobNotification, id=job_id)

    # Check if the job has already been applied for by the customer
    _, created = AppliedJob.objects.get_or_create(customer=customer, job=job)
    if not created:
        return HttpResponse("You have already applied for this job.")

    return redirect('job_seeker_home', username=username)

def application_history(request, username):
    customer = get_object_or_404(Customer, username=username)
    applied_jobs = AppliedJob.objects.filter(customer=customer).select_related('job')
    return render(request, 'delivery/application.html', {
        'applied_jobs': applied_jobs,
        'username': username,
    })