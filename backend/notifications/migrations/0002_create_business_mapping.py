# Generated migration for business_mapping table

from django.db import migrations, models
import django.db.models.deletion


class Migration(migrations.Migration):

    dependencies = [
        # Add any dependencies here if needed
    ]

    operations = [
        migrations.CreateModel(
            name='BusinessMapping',
            fields=[
                ('id', models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name='ID')),
                ('user_id', models.BigIntegerField()),
                ('business_id', models.CharField(max_length=50)),
                ('status', models.BooleanField(default=True)),
                ('created_at', models.DateTimeField(auto_now_add=True)),
                ('updated_at', models.DateTimeField(auto_now=True)),
            ],
            options={
                'db_table': 'business_mapping',
            },
        ),
        migrations.AlterUniqueTogether(
            name='businessmapping',
            unique_together={('user_id',)},
        ),
        migrations.AddIndex(
            model_name='businessmapping',
            index=models.Index(fields=['business_id'], name='fk_bm_business'),
        ),
        migrations.RunSQL(
            "ALTER TABLE business_mapping ADD CONSTRAINT fk_bm_business FOREIGN KEY (business_id) REFERENCES businesses (business_id) ON DELETE CASCADE;",
            reverse_sql="ALTER TABLE business_mapping DROP FOREIGN KEY fk_bm_business;"
        ),
    ]
