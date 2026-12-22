# Generated for Wave 2 (W2-03 / W2-04): Expand-Only migration adding DesktopTokenRevocation
# (D-72 instant bearer kickout) and widening StoreFile.purpose / content_type for voc_dataset.
import uuid

from django.conf import settings
from django.db import migrations, models
import django.db.models.deletion


class Migration(migrations.Migration):

    dependencies = [
        ('backend', '0025_store_draft_review_record'),
    ]

    operations = [
        migrations.AlterField(
            model_name='storefile',
            name='purpose',
            field=models.CharField(
                choices=[('input', 'input'), ('appeal', 'appeal'), ('voc_dataset', 'voc_dataset')],
                max_length=16,
            ),
        ),
        migrations.AlterField(
            model_name='storefile',
            name='content_type',
            field=models.CharField(max_length=40),
        ),
        migrations.CreateModel(
            name='DesktopTokenRevocation',
            fields=[
                ('id', models.UUIDField(default=uuid.uuid4, editable=False, primary_key=True, serialize=False)),
                ('issuer', models.CharField(max_length=512)),
                ('subject', models.CharField(max_length=255)),
                ('jti', models.CharField(blank=True, default='', max_length=128)),
                ('revoked_before', models.DateTimeField()),
                ('reason', models.CharField(blank=True, default='', max_length=200)),
                ('created_at', models.DateTimeField(auto_now_add=True)),
                ('revoked_by', models.ForeignKey(
                    blank=True,
                    null=True,
                    on_delete=django.db.models.deletion.PROTECT,
                    related_name='+',
                    to=settings.AUTH_USER_MODEL,
                )),
            ],
            options={
                'indexes': [
                    models.Index(fields=['issuer', 'subject', 'revoked_before'], name='desktop_rev_iss_sub_idx'),
                    models.Index(fields=['jti'], name='desktop_rev_jti_idx'),
                ],
            },
        ),
    ]
