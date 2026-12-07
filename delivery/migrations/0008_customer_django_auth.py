import django.conf
import django.db.models.deletion
from django.contrib.auth.hashers import make_password
from django.db import migrations, models


def migrate_customers_to_auth_users(apps, schema_editor):
    Customer = apps.get_model('delivery', 'Customer')
    User = apps.get_model('auth', 'User')
    database = schema_editor.connection.alias

    for customer in Customer.objects.using(database).all().iterator():
        if User.objects.using(database).filter(username=customer.username).exists():
            raise RuntimeError(
                'Cannot migrate customer because a Django user with the same username already exists.'
            )

        user = User.objects.using(database).create(
            username=customer.username,
            email=customer.email,
            password=make_password(customer.password or None),
            is_staff=customer.username.casefold() == 'admin',
        )
        Customer.objects.using(database).filter(pk=customer.pk).update(user_id=user.pk)


class Migration(migrations.Migration):

    dependencies = [
        ('delivery', '0007_appliedjob_status'),
        migrations.swappable_dependency(django.conf.settings.AUTH_USER_MODEL),
    ]

    operations = [
        migrations.AddField(
            model_name='customer',
            name='user',
            field=models.OneToOneField(
                null=True,
                on_delete=django.db.models.deletion.CASCADE,
                related_name='customer',
                to=django.conf.settings.AUTH_USER_MODEL,
            ),
        ),
        migrations.RunPython(migrate_customers_to_auth_users),
        migrations.AlterField(
            model_name='customer',
            name='user',
            field=models.OneToOneField(
                on_delete=django.db.models.deletion.CASCADE,
                related_name='customer',
                to=django.conf.settings.AUTH_USER_MODEL,
            ),
        ),
        migrations.RemoveField(
            model_name='customer',
            name='password',
        ),
        migrations.RemoveField(
            model_name='customer',
            name='email',
        ),
        migrations.RemoveField(
            model_name='customer',
            name='username',
        ),
    ]
