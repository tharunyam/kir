# Generated migration for grocery fields in DashboardSnapshot
from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ('kirazee_admin', '0001_initial'),
    ]

    operations = [
        migrations.AddField(
            model_name='dashboardsnapshot',
            name='grocery_revenue',
            field=models.DecimalField(decimal_places=2, default=0, max_digits=12),
        ),
        migrations.AddField(
            model_name='dashboardsnapshot',
            name='grocery_orders',
            field=models.IntegerField(default=0),
        ),
    ]
