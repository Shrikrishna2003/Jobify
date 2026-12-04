from django.contrib import admin

from .models import Customer, JobNotification, AppliedJob, SavedJob

# Register your models here.
admin.site.register(Customer)
admin.site.register(JobNotification)
admin.site.register(AppliedJob)
admin.site.register(SavedJob)