# Generated for customer mobile field length update.
from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ("delivery", "0012_customer_business_email_customer_company_legal_name_and_more"),
    ]

    operations = [
        migrations.AlterField(
            model_name="customer",
            name="mobile",
            field=models.CharField(max_length=15),
        ),
    ]
