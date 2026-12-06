import django.db.models.deletion
import uuid
from django.conf import settings
from django.db import migrations, models


def retire_empty_installation(apps, schema_editor):
    alias = schema_editor.connection.alias
    for name in ("StaffAudit", "StaffAppointment", "StaffAccessRequest"):
        if apps.get_model("identity", name).objects.using(alias).exists():
            raise RuntimeError("Retain the staff schema while it contains appointments, requests or audit evidence.")
    if apps.get_model("identity", "StaffBootstrap").objects.using(alias).exists():
        apps.get_model("auth", "Group").objects.using(alias).filter(name__in=[
            "90nutmegs.staff." + role for role in
            ("security", "audit", "billing", "export", "moderation", "operations", "recovery", "responder")
        ]).delete()
    apps.get_model("auth", "Permission").objects.using(alias).filter(
        content_type__app_label="identity", content_type__model="staffappointment"
    ).delete()


class Migration(migrations.Migration):

    dependencies = [
        ('identity', '0004_social_identity'),
    ]

    operations = [
        migrations.CreateModel(
            name='StaffAccessRequest',
            fields=[
                ('id', models.UUIDField(default=uuid.uuid4, editable=False, primary_key=True, serialize=False)),
                ('requester_id', models.UUIDField()),
                ('requester_appointment', models.UUIDField()),
                ('idempotency_key', models.UUIDField()),
                ('approver_id', models.UUIDField(null=True)),
                ('subject_id', models.UUIDField()),
                ('subject_revision', models.PositiveBigIntegerField()),
                ('role', models.CharField(choices=[('security', 'Access custodian'), ('audit', 'Audit reader'), ('billing', 'Billing operator'), ('export', 'Export operator'), ('moderation', 'Moderation reviewer'), ('operations', 'Destructive operations reviewer'), ('recovery', 'Emergency custodian'), ('responder', 'Temporary incident responder')], max_length=16)),
                ('factor_id', models.PositiveBigIntegerField()),
                ('proof_id', models.BigIntegerField()),
                ('ticket', models.UUIDField()),
                ('expires_at', models.DateTimeField()),
                ('approved_at', models.DateTimeField(null=True)),
            ],
            options={
                'default_permissions': (),
                'constraints': [models.CheckConstraint(condition=models.Q(('requester_id', models.F('subject_id')), _negated=True), name='identity_staff_distinct_requester'), models.CheckConstraint(condition=models.Q(models.Q(('approved_at__isnull', True), ('approver_id__isnull', True)), models.Q(('approved_at__isnull', False), ('approver_id__isnull', False), models.Q(('approver_id', models.F('requester_id')), _negated=True), models.Q(('approver_id', models.F('subject_id')), _negated=True)), _connector='OR'), name='identity_staff_two_approvers'), models.UniqueConstraint(condition=models.Q(('role', 'responder')), fields=('requester_id', 'idempotency_key'), name='identity_staff_emergency_key'), models.UniqueConstraint(condition=models.Q(('role', 'responder'), _negated=True), fields=('requester_id', 'idempotency_key'), name='identity_staff_proposal_key')],
            },
        ),
        migrations.CreateModel(
            name='StaffAudit',
            fields=[
                ('id', models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name='ID')),
                ('actor_id', models.UUIDField(null=True)),
                ('idempotency_key', models.UUIDField(null=True)),
                ('subject_id', models.UUIDField()),
                ('action', models.CharField(max_length=24)),
                ('correlation_id', models.UUIDField(default=uuid.uuid4)),
                ('role', models.CharField(blank=True, choices=[('security', 'Access custodian'), ('audit', 'Audit reader'), ('billing', 'Billing operator'), ('export', 'Export operator'), ('moderation', 'Moderation reviewer'), ('operations', 'Destructive operations reviewer'), ('recovery', 'Emergency custodian'), ('responder', 'Temporary incident responder')], max_length=16)),
                ('request_id', models.UUIDField(null=True)),
                ('ticket', models.UUIDField()),
                ('created_at', models.DateTimeField(auto_now_add=True)),
            ],
            options={
                'default_permissions': (),
                'indexes': [models.Index(fields=['subject_id', '-id'], name='identity_staff_audit_subject')],
                'constraints': [models.UniqueConstraint(condition=models.Q(('action', 'deprovisioned')), fields=('actor_id', 'idempotency_key'), name='identity_staff_revocation_key')],
            },
        ),
        migrations.CreateModel(
            name='StaffBootstrap',
            fields=[
                ('id', models.PositiveSmallIntegerField(default=1, primary_key=True, serialize=False)),
            ],
            options={
                'default_permissions': (),
                'constraints': [models.CheckConstraint(condition=models.Q(('pk', 1)), name='identity_staff_once')],
            },
        ),
        migrations.CreateModel(
            name='StaffAppointment',
            fields=[
                ('id', models.UUIDField(default=uuid.uuid4, editable=False, primary_key=True, serialize=False)),
                ('role', models.CharField(choices=[('security', 'Access custodian'), ('audit', 'Audit reader'), ('billing', 'Billing operator'), ('export', 'Export operator'), ('moderation', 'Moderation reviewer'), ('operations', 'Destructive operations reviewer'), ('recovery', 'Emergency custodian'), ('responder', 'Temporary incident responder')], max_length=16)),
                ('factor_id', models.PositiveBigIntegerField()),
                ('ticket', models.UUIDField()),
                ('starts_at', models.DateTimeField()),
                ('ends_at', models.DateTimeField(null=True)),
                ('user', models.OneToOneField(on_delete=django.db.models.deletion.CASCADE, to=settings.AUTH_USER_MODEL)),
            ],
            options={
                'permissions': [('enter_staff', 'Enter the staff service'), ('read_staff_audit', 'Read platform staff access audit'), ('grant_staff', 'Propose and approve staff appointments'), ('revoke_staff', 'End a staff appointment'), ('emergency_staff', 'Authorize temporary incident response'), ('staff_billing', 'Pass the platform billing permission check'), ('staff_export', 'Pass the platform export permission check'), ('staff_moderation', 'Pass the platform moderation permission check'), ('staff_destructive', 'Pass the platform destructive-action permission check')],
                'default_permissions': (),
                'constraints': [models.CheckConstraint(condition=models.Q(('ends_at__isnull', True), ('ends_at__gt', models.F('starts_at')), _connector='OR'), name='identity_staff_tenure')],
            },
        ),
        migrations.RunSQL(
            """
            CREATE FUNCTION public.identity_protect_staff_audit() RETURNS trigger
            LANGUAGE plpgsql SET search_path = pg_catalog, pg_temp AS $$
            BEGIN
                IF TG_OP = 'DELETE' AND OLD.created_at <= CURRENT_TIMESTAMP - INTERVAL '365 days' THEN
                    RETURN OLD;
                END IF;
                RAISE EXCEPTION 'Staff audit evidence is protected' USING ERRCODE = '23514';
            END;
            $$;
            CREATE TRIGGER identity_staff_audit_immutable BEFORE UPDATE OR DELETE ON public.identity_staffaudit
            FOR EACH ROW EXECUTE FUNCTION public.identity_protect_staff_audit();
            """,
            "DROP TRIGGER identity_staff_audit_immutable ON public.identity_staffaudit; "
            "DROP FUNCTION public.identity_protect_staff_audit();",
        ),
        migrations.RunSQL(
            """
            CREATE FUNCTION public.identity_immutable_staff_record() RETURNS trigger
            LANGUAGE plpgsql SET search_path = pg_catalog, pg_temp AS $$
            BEGIN
                RAISE EXCEPTION 'Replace this staff decision through its owner' USING ERRCODE = '23514';
            END;
            $$;
            CREATE TRIGGER identity_staff_fixed_tenure BEFORE UPDATE ON public.identity_staffappointment
            FOR EACH ROW EXECUTE FUNCTION public.identity_immutable_staff_record();
            CREATE TRIGGER identity_staff_bootstrap_once BEFORE UPDATE OR DELETE ON public.identity_staffbootstrap
            FOR EACH ROW EXECUTE FUNCTION public.identity_immutable_staff_record();

            CREATE FUNCTION public.identity_approve_staff_request() RETURNS trigger
            LANGUAGE plpgsql SET search_path = pg_catalog, pg_temp AS $$
            BEGIN
                IF OLD.approved_at IS NULL AND NEW.approved_at IS NOT NULL
                   AND (to_jsonb(NEW) - 'approved_at' - 'approver_id') = (to_jsonb(OLD) - 'approved_at' - 'approver_id') THEN
                    RETURN NEW;
                END IF;
                RAISE EXCEPTION 'Staff request intent is immutable' USING ERRCODE = '23514';
            END;
            $$;
            CREATE TRIGGER identity_staff_bind_request BEFORE UPDATE ON public.identity_staffaccessrequest
            FOR EACH ROW EXECUTE FUNCTION public.identity_approve_staff_request();
            """,
            "DROP TRIGGER identity_staff_bind_request ON public.identity_staffaccessrequest; "
            "DROP FUNCTION public.identity_approve_staff_request(); "
            "DROP TRIGGER identity_staff_fixed_tenure ON public.identity_staffappointment; "
            "DROP TRIGGER identity_staff_bootstrap_once ON public.identity_staffbootstrap; "
            "DROP FUNCTION public.identity_immutable_staff_record();",
        ),
        migrations.RunPython(migrations.RunPython.noop, retire_empty_installation),
    ]
