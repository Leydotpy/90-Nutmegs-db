import django.db.models.deletion
from django.db import migrations, models


def retire_privileged_grants(apps, schema_editor):
    apps.get_model("oidc_toolkit", "GrantWindow").objects.using(schema_editor.connection.alias).filter(
        adminproof__appointment__isnull=False
    ).delete()


class Migration(migrations.Migration):

    dependencies = [
        ('bff', '0001_initial'),
        ('identity', '0005_staff_access'),
        ('mfa_sessions', '0002_retire_reversible_recovery'),
    ]

    operations = [
        migrations.AddField(
            model_name='adminproof',
            name='appointment',
            field=models.ForeignKey(null=True, on_delete=django.db.models.deletion.CASCADE, to='identity.staffappointment'),
        ),
        migrations.AddField(
            model_name='adminproof',
            name='proved_at',
            field=models.DateTimeField(null=True),
        ),
        migrations.RunPython(migrations.RunPython.noop, retire_privileged_grants),
    ]
