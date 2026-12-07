from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ('delivery', '0008_customer_django_auth'),
    ]

    operations = [
        migrations.AddField(
            model_name='customer',
            name='role',
            field=models.CharField(
                choices=[
                    ('candidate', 'Candidate'),
                    ('recruiter_pending', 'Recruiter request pending'),
                    ('recruiter', 'Recruiter'),
                ],
                default='candidate',
                max_length=20,
            ),
        ),
        migrations.AddField(
            model_name='appliedjob',
            name='resume',
            field=models.FileField(blank=True, upload_to='resumes/%Y/%m/'),
        ),
    ]
