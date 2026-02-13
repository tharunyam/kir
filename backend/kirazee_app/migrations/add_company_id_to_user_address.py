# Generated migration to add company_id to UserAddress
from django.db import migrations, models
import django.db.models.deletion


class Migration(migrations.Migration):

    dependencies = [
        ('kirazee_app', 'previous_migration'),  # Replace with actual last migration
        ('kirazee_app', '0001_initial'),  # CompanyRegistration migration
    ]

    operations = [
        migrations.AddField(
            model_name='useraddress',
            name='company_id',
            field=models.IntegerField(blank=True, null=True, help_text='Company ID if this is a company address'),
        ),
        migrations.AddIndex(
            model_name='useraddress',
            index=models.Index(fields=['company_id'], name='idx_user_address_company_id'),
        ),
        migrations.AddIndex(
            model_name='useraddress',
            index=models.Index(fields=['user_id', 'company_id'], name='idx_user_address_user_company'),
        ),
    ]
