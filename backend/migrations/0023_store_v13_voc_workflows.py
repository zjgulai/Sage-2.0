# Generated manually for Sage Store v1.3 VOC workflow alignment.

from django.db import migrations

V13_VOC_WORKFLOWS = (
    ('voc-opportunity-insight', 'VOC 机会点洞察', 'VOC opportunity insight'),
    ('voc-nps-estimation', 'VOC NPS 测算', 'VOC NPS estimation'),
)


def seed_v13_voc_workflows(apps, schema_editor):
    StoreWorkflow = apps.get_model('backend', 'StoreWorkflow')
    for slug, name_zh, name_en in V13_VOC_WORKFLOWS:
        StoreWorkflow.objects.get_or_create(
            slug=slug,
            defaults={'status': 'preparing', 'name_zh': name_zh, 'name_en': name_en},
        )


def unseed_v13_voc_workflows(apps, schema_editor):
    StoreWorkflow = apps.get_model('backend', 'StoreWorkflow')
    StoreWorkflow.objects.filter(slug__in=[slug for slug, _, _ in V13_VOC_WORKFLOWS]).delete()


class Migration(migrations.Migration):

    dependencies = [
        ('backend', '0022_store_drafts'),
    ]

    operations = [
        migrations.RunPython(seed_v13_voc_workflows, reverse_code=unseed_v13_voc_workflows),
    ]
