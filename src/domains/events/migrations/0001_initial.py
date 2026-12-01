import django.utils.timezone
import uuid
from django.db import migrations, models


class Migration(migrations.Migration):

    initial = True

    dependencies = [
    ]

    operations = [
        migrations.CreateModel(
            name='OperatorAudit',
            fields=[
                ('id', models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name='ID')),
                ('actor', models.CharField(max_length=63)),
                ('action', models.CharField(max_length=12)),
                ('tenant_id', models.UUIDField(null=True)),
                ('record_id', models.UUIDField(null=True)),
                ('reason', models.CharField(max_length=32)),
                ('created_at', models.DateTimeField(db_index=True, default=django.utils.timezone.now)),
            ],
        ),
        migrations.CreateModel(
            name='EventRecord',
            fields=[
                ('mailbox', models.CharField(max_length=64)),
                ('producer', models.CharField(max_length=40)),
                ('tenant_id', models.UUIDField(null=True)),
                ('aggregate_type', models.CharField(max_length=32)),
                ('aggregate_id', models.UUIDField()),
                ('id', models.UUIDField(default=uuid.uuid4, editable=False, primary_key=True, serialize=False)),
                ('event_id', models.UUIDField()),
                ('audience', models.CharField(max_length=40)),
                ('event_type', models.CharField(max_length=64)),
                ('schema_version', models.PositiveIntegerField()),
                ('sequence', models.PositiveBigIntegerField()),
                ('digest', models.CharField(max_length=64)),
                ('frame', models.BinaryField(null=True)),
                ('state', models.CharField(choices=[('pending', 'Pending'), ('leased', 'Leased'), ('done', 'Done'), ('dead', 'Dead')], default='pending', max_length=8)),
                ('attempts', models.PositiveSmallIntegerField(default=0)),
                ('available_at', models.DateTimeField(default=django.utils.timezone.now)),
                ('lease_token', models.UUIDField(null=True)),
                ('lease_until', models.DateTimeField(null=True)),
                ('reason', models.CharField(blank=True, max_length=32)),
                ('created_at', models.DateTimeField(default=django.utils.timezone.now)),
                ('settled_at', models.DateTimeField(null=True)),
            ],
            options={
                'indexes': [models.Index(fields=['tenant_id', '-created_at'], name='event_ops_scope'), models.Index(fields=['mailbox', 'producer', 'audience', 'tenant_id', 'state', 'available_at'], name='event_ready'), models.Index(condition=models.Q(('state', 'leased')), fields=['lease_until'], name='event_lease_expiry'), models.Index(condition=models.Q(('state__in', ['done', 'dead'])), fields=['settled_at'], name='event_retention')],
                'constraints': [models.UniqueConstraint(fields=('mailbox', 'event_id'), name='event_mailbox_identity'), models.UniqueConstraint(fields=('mailbox', 'producer', 'tenant_id', 'aggregate_type', 'aggregate_id', 'sequence'), name='event_mailbox_sequence', nulls_distinct=False), models.CheckConstraint(condition=models.Q(('schema_version__gt', 0), ('sequence__gt', 0)), name='event_positive_version'), models.CheckConstraint(condition=models.Q(models.Q(('frame__isnull', False), ('lease_token', None), ('lease_until', None), ('settled_at', None), ('state', 'pending')), models.Q(('frame__isnull', False), ('lease_token__isnull', False), ('lease_until__isnull', False), ('settled_at', None), ('state', 'leased')), models.Q(('lease_token', None), ('lease_until', None), ('settled_at__isnull', False), ('state__in', ['done', 'dead'])), _connector='OR'), name='event_record_lifecycle')],
            },
        ),
        migrations.CreateModel(
            name='QuarantinedMessage',
            fields=[
                ('id', models.UUIDField(default=uuid.uuid4, editable=False, primary_key=True, serialize=False)),
                ('mailbox', models.CharField(max_length=64)),
                ('producer', models.CharField(max_length=40)),
                ('audience', models.CharField(max_length=40)),
                ('tenant_id', models.UUIDField(null=True)),
                ('digest', models.CharField(max_length=64)),
                ('reason', models.CharField(max_length=32)),
                ('created_at', models.DateTimeField(db_index=True, default=django.utils.timezone.now)),
            ],
            options={
                'indexes': [models.Index(fields=['tenant_id', '-created_at'], name='quarantine_ops_scope')],
                'constraints': [models.UniqueConstraint(fields=('mailbox', 'producer', 'audience', 'tenant_id', 'digest', 'reason'), name='event_quarantine_once', nulls_distinct=False)],
            },
        ),
        migrations.CreateModel(
            name='StreamPosition',
            fields=[
                ('id', models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name='ID')),
                ('mailbox', models.CharField(max_length=64)),
                ('producer', models.CharField(max_length=40)),
                ('tenant_id', models.UUIDField(null=True)),
                ('aggregate_type', models.CharField(max_length=32)),
                ('aggregate_id', models.UUIDField()),
                ('sequence', models.PositiveBigIntegerField(default=0)),
            ],
            options={
                'constraints': [models.UniqueConstraint(fields=('mailbox', 'producer', 'tenant_id', 'aggregate_type', 'aggregate_id'), name='event_stream_scope', nulls_distinct=False)],
            },
        ),
    ]
