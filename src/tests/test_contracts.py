import asyncio
import json
from dataclasses import replace
from datetime import UTC, datetime, timedelta
from pathlib import Path
from unittest import IsolatedAsyncioTestCase, TestCase
from unittest.mock import AsyncMock, patch
from uuid import uuid4

from google.protobuf import descriptor_pb2 as pb
from google.protobuf import descriptor_pool, json_format, message_factory, text_format
from google.protobuf.timestamp_pb2 import DESCRIPTOR as TIMESTAMP_DESCRIPTOR

from integrations.commands import apply_control, validate_command
from integrations.control import inspect_control, require_capability, validate_query, validate_reply
from integrations.ports import publish_event
from integrations.registry import EVENTS, MAX_WIRE_BYTES, published_registry
from integrations.validation import (
    ContractError,
    DeliveryOrder,
    MachinePeer,
    decode_event,
    delivery_order,
    instant,
    match_result,
    validate_event,
)
from nutmegs.contracts.v1 import services_pb2 as w
from scripts.contracts import BASELINE, preserves, preserves_registry
from tests.service_fakes import FixtureCommands, FixtureControl, MemoryTransport

EXAMPLES = Path(__file__).resolve().parents[2] / "contracts/v1/examples"
NOW = datetime(2026, 11, 28, 12, tzinfo=UTC)
TENANT = "00000000-0000-0000-0000-000000000067"


def sample(name):
    return json_format.Parse((EXAMPLES / (name + ".json")).read_text(), w.Event())


def machine(service, audience, scope, tenant=TENANT):
    return MachinePeer(
        service, audience, frozenset({scope}), frozenset({tenant}) if tenant else frozenset()
    )


def credentials(event):
    # Test identities are independent of both the event assertions and the runtime registry.
    routes = {
        "job_submitted": ("django.jobs", "processor.audio", "job.submit"),
        "job_cancel_requested": ("django.jobs", "processor.audio", "job.cancel"),
        "job_result": ("processor.audio", "django.jobs", "job.result"),
        "identity_lifecycle": ("django.identity", "identity.lifecycle", "identity.publish"),
        "live_changed": ("media.plane", "django.live", "live.publish"),
        "recording_completed": ("media.plane", "django.live", "live.publish"),
    }
    return machine(
        *routes[event.WhichOneof("payload")], tenant=TENANT if event.HasField("tenant_id") else None
    )


def control_samples():
    for pair in json.loads((EXAMPLES / "control.json").read_text()):
        request = json_format.ParseDict(pair["query"], w.ControlQuery())
        reply = json_format.ParseDict(pair["reply"], w.ControlReply())
        kind = request.WhichOneof("query")
        caller = machine(pair["reader"], pair["service"], f"inspect.{kind}")
        responder = machine(pair["service"], pair["reader"], f"reply.{kind}")
        yield request, reply, caller, responder


class EventTests(TestCase):
    def test_all_registered_examples_parse_and_round_trip(self):
        covered = set()
        for f in EXAMPLES.glob("*.json"):
            if f.stem in ("control", "commands"):
                continue
            event = sample(f.stem)
            with self.subTest(topic=event.type):
                self.assertEqual(
                    decode_event(
                        event.SerializeToString(),
                        credentials(event),
                        audience=credentials(event).audience,
                        now=NOW,
                    ),
                    event,
                )
                covered.add(event.type)
        self.assertEqual(covered, set(EVENTS))

    def test_rejects_malformed_oversize_unknown_version_topic_or_body(self):
        event = sample("submit")
        peer = credentials(event)
        for data in (b"", b"\xff", b"x" * (MAX_WIRE_BYTES + 1)):
            with self.assertRaises(ContractError):
                decode_event(data, peer, audience=peer.audience, now=NOW)
        for attr, value in (
            ("schema_version", 2),
            ("type", "future.topic"),
            ("aggregate_version", 0),
            ("aggregate_id", str(uuid4())),
            ("aggregate_type", "user"),
            ("event_id", "not-an-id"),
            ("causation_id", event.event_id),
            ("tenant_id", ""),
        ):
            with self.subTest(attr=attr), self.assertRaises(ContractError):
                changed = sample("submit")
                setattr(changed, attr, value)
                validate_event(changed, peer, now=NOW)
        event.identity_lifecycle.state = w.DELETED
        with self.assertRaises(ContractError):
            validate_event(event, peer, now=NOW)

    def test_workload_scope_audience_tenant_and_operation_owner(self):
        event = sample("result")
        peer = credentials(event)
        for bad in (
            replace(peer, service="90nutmegs-admin"),
            replace(peer, service="processor.video"),
            replace(peer, audience="90nutmegs-web"),
            replace(peer, scopes=frozenset({"openid"})),
            replace(peer, tenants=frozenset({str(uuid4())})),
        ):
            with self.subTest(peer=bad), self.assertRaisesRegex(ContractError, "DENIED"):
                validate_event(event, bad, now=NOW)
        with self.assertRaisesRegex(ContractError, "DENIED"):
            decode_event(event.SerializeToString(), peer, audience="django.live", now=NOW)
        event.job_result.attempt.capability.operation = w.VIDEO_ENCODE
        with self.assertRaisesRegex(ContractError, "DENIED"):
            validate_event(event, peer, now=NOW)

    def test_identity_has_only_immutable_subject_state_and_sequence(self):
        event = sample("identity")
        peer = credentials(event)
        self.assertEqual(list(event.identity_lifecycle.DESCRIPTOR.fields_by_name), ["state"])
        for state in (w.ACTIVE, w.SUSPENDED, w.DELETION_PENDING, w.DELETED):
            event.identity_lifecycle.state = state
            validate_event(event, peer, now=NOW)
        with self.assertRaisesRegex(ContractError, "DENIED"):
            validate_event(event, replace(peer, service="django.jobs"), now=NOW)
        event.tenant_id = TENANT
        with self.assertRaises(ContractError):
            validate_event(event, peer, now=NOW)
        event.ClearField("tenant_id")
        event.aggregate_id = "upstream|someone@example.org"
        with self.assertRaises(ContractError):
            validate_event(event, peer, now=NOW)

    def test_input_refs_attempts_profiles_and_time_are_bounded(self):
        for field, mutate in (
            (
                "object",
                lambda r: setattr(r.inputs[0], "object_id", "https://example.invalid/upload"),
            ),
            ("no input", lambda r: r.ClearField("inputs")),
            ("duplicate input", lambda r: r.inputs.append(r.inputs[0])),
            ("attempt", lambda r: setattr(r.attempt, "number", 6)),
            ("profile", lambda r: setattr(r.attempt.capability, "profile_version", 2)),
            ("unknown operation", lambda r: setattr(r.attempt.capability, "operation", 500)),
            ("no deadline", lambda r: r.ClearField("deadline")),
            ("long deadline", lambda r: r.deadline.FromDatetime(NOW + timedelta(days=2))),
            ("sub-microsecond", lambda r: setattr(r.deadline, "nanos", 1)),
        ):
            with self.subTest(field=field), self.assertRaises(ContractError):
                event = sample("submit")
                mutate(event.job_submitted)
                validate_event(event, credentials(event), now=NOW)

    def test_result_requires_verified_shape_and_consistent_retry_category(self):
        event = sample("result")
        report = event.job_result
        peer = credentials(event)
        for field, value in (("kind", 0), ("sha256", "wrong"), ("size_bytes", 0)):
            with self.subTest(field=field), self.assertRaises(ContractError):
                bad = sample("result")
                setattr(bad.job_result.outputs[0], field, value)
                validate_event(bad, peer, now=NOW)
        report.state = w.FAILED
        with self.assertRaises(ContractError):
            validate_event(event, peer, now=NOW)
        report.ClearField("outputs")
        for failure, retryable in (
            (w.BAD_INPUT, False),
            (w.UNAVAILABLE, True),
            (w.OVER_CAPACITY, True),
        ):
            report.failure, report.retryable = failure, retryable
            validate_event(event, peer, now=NOW)
            report.retryable = not retryable
            with self.assertRaises(ContractError):
                validate_event(event, peer, now=NOW)
        for state, reason in ((w.CANCELLED, 0), (w.EXPIRED, w.DEADLINE_EXCEEDED)):
            report.state, report.failure, report.retryable = state, reason, False
            validate_event(event, peer, now=NOW)

    def test_match_checks_active_lease_scope_deadline_and_immutable_outputs(self):
        submitted, result = sample("submit"), sample("result")
        match_result(submitted, result, state=w.RUNNING, now=NOW)
        for state in (w.QUEUED, w.CANCELLED, w.FAILED, w.SUCCEEDED, w.EXPIRED):
            with self.subTest(state=state), self.assertRaisesRegex(ContractError, "CONFLICT"):
                match_result(submitted, result, state=state, now=NOW)
        with self.assertRaisesRegex(ContractError, "DEADLINE_EXCEEDED"):
            match_result(
                submitted, result, state=w.RUNNING, now=instant(submitted.job_submitted.deadline)
            )
        for mutate in (
            lambda e: setattr(e, "tenant_id", str(uuid4())),
            lambda e: setattr(e, "causation_id", str(uuid4())),
            lambda e: setattr(e, "correlation_id", str(uuid4())),
            lambda e: setattr(e.job_result.attempt, "attempt_id", str(uuid4())),
            lambda e: setattr(
                e.job_result.outputs[0].object,
                "object_id",
                submitted.job_submitted.inputs[0].object_id,
            ),
        ):
            old = sample("result")
            mutate(old)
            with self.assertRaises(ContractError):
                match_result(submitted, old, state=w.RUNNING, now=NOW)

    def test_sequence_duplicate_stale_gap_and_next(self):
        for sequence, seen, expected in (
            (2, True, DeliveryOrder.DUPLICATE),
            (2, False, DeliveryOrder.STALE),
            (4, False, DeliveryOrder.GAP),
            (3, False, DeliveryOrder.NEXT),
        ):
            self.assertEqual(delivery_order(sequence, last_applied=2, seen_event=seen), expected)


class CompatibilityTests(TestCase):
    def baseline(self):
        return text_format.Parse(BASELINE.read_text(), pb.FileDescriptorProto())

    def test_published_descriptor_rejects_breaks(self):
        old = self.baseline()
        for description, mutate in (
            ("number", lambda f: setattr(f.message_type[0].field[0], "number", 90)),
            ("name", lambda f: setattr(f.message_type[0].field[0], "name", "renamed")),
            (
                "type",
                lambda f: setattr(
                    f.message_type[0].field[0], "type", pb.FieldDescriptorProto.TYPE_BYTES
                ),
            ),
            (
                "presence",
                lambda f: setattr(
                    f.message_type[0].field[0], "label", pb.FieldDescriptorProto.LABEL_REPEATED
                ),
            ),
            ("json", lambda f: setattr(f.message_type[0].field[0], "json_name", "other")),
            ("removed", lambda f: f.message_type.pop()),
            ("enum", lambda f: setattr(f.enum_type[0].value[1], "number", 999)),
            (
                "oneof",
                lambda f: (
                    next(m for m in f.message_type if m.name == "Event")
                    .field[-1]
                    .ClearField("oneof_index")
                ),
            ),
            ("rpc", lambda f: setattr(f.service[0].method[0], "server_streaming", True)),
            ("namespace", lambda f: setattr(f, "package", "other.v1")),
        ):
            with self.subTest(description=description), self.assertRaises(ValueError):
                changed = self.baseline()
                mutate(changed)
                preserves(old, changed)

    def test_registry_keeps_existing_authority_and_capability_numbers(self):
        original = published_registry()
        for group, name, field, value in (
            ("events", "identity.lifecycle.changed", "producer", "django.jobs"),
            ("events", "processing.job.submitted", "scope", "identity.publish"),
            ("operations", "AUDIO_PROBE", "number", 123),
            ("operations", "AUDIO_PROBE", "profile_versions", []),
        ):
            changed = published_registry()
            changed[group][name][field] = value
            with self.assertRaises(ValueError):
                preserves_registry(original, changed)
        changed = published_registry()
        changed["operations"]["AUDIO_PROBE"]["profile_versions"].append(2)
        preserves_registry(original, changed)

    def test_extended_nested_messages_match_known_job_object_and_capability_keys(self):
        descriptor = self.baseline()
        for name in ("Attempt", "ObjectRevision", "Capability"):
            message = next(m for m in descriptor.message_type if m.name == name)
            message.field.add(
                name="additive_info",
                number=100,
                type=pb.FieldDescriptorProto.TYPE_UINT32,
                label=pb.FieldDescriptorProto.LABEL_OPTIONAL,
            )
        pool = descriptor_pool.DescriptorPool()
        pool.AddSerializedFile(TIMESTAMP_DESCRIPTOR.serialized_pb)
        pool.Add(descriptor)

        def extended(name, current):
            cls = message_factory.GetMessageClass(
                pool.FindMessageTypeByName("nutmegs.contracts.v1." + name)
            )
            return cls.FromString(current.SerializeToString())

        request, result = sample("submit"), sample("result")
        upgraded = extended("Event", result)
        upgraded.job_result.attempt.additive_info = 7
        result = w.Event.FromString(upgraded.SerializeToString())
        match_result(request, result, state=w.RUNNING, now=NOW)
        required = request.job_submitted.attempt.capability
        offers = extended("Capabilities", w.Capabilities(supported=[required]))
        offers.supported[0].additive_info = 1
        require_capability(w.Capabilities.FromString(offers.SerializeToString()), required)
        query, reply, caller, responder = next(
            p for p in control_samples() if p[1].HasField("object")
        )
        newer = extended("ControlReply", reply)
        newer.object.object.additive_info = 1
        validate_reply(
            query,
            w.ControlReply.FromString(newer.SerializeToString()),
            responder,
            responder.service,
            caller.service,
        )

    def test_additive_field_survives_an_older_binary_reader(self):
        old = self.baseline()
        future = self.baseline()
        event = next(m for m in future.message_type if m.name == "Event")
        event.field.add(
            name="diagnostic_code",
            number=100,
            type=pb.FieldDescriptorProto.TYPE_UINT32,
            label=pb.FieldDescriptorProto.LABEL_OPTIONAL,
        )
        preserves(old, future)
        pool = descriptor_pool.DescriptorPool()
        pool.AddSerializedFile(TIMESTAMP_DESCRIPTOR.serialized_pb)
        pool.Add(future)
        later = message_factory.GetMessageClass(
            pool.FindMessageTypeByName("nutmegs.contracts.v1.Event")
        )
        base = sample("identity")
        message = later.FromString(base.SerializeToString())
        message.diagnostic_code = 77
        admitted = decode_event(
            message.SerializeToString(), credentials(base), audience="identity.lifecycle", now=NOW
        )
        self.assertEqual(later.FromString(admitted.SerializeToString()).diagnostic_code, 77)


class TransportTests(IsolatedAsyncioTestCase):
    async def test_control_for_each_fixture_and_negotiation(self):
        for request, reply, caller, responder in control_samples():
            fake = FixtureControl(request, reply, responder)
            actual = await inspect_control(
                fake, responder.service, request, caller, clock=lambda: NOW
            )
            self.assertEqual(actual, reply)
            self.assertEqual(fake.calls, 1)
            if request.WhichOneof("query") == "capabilities":
                require_capability(
                    actual.capabilities,
                    w.Capability(operation=w.AUDIO_NORMALISE, profile_version=1),
                )
                with self.assertRaisesRegex(ContractError, "UNSUPPORTED"):
                    require_capability(
                        actual.capabilities,
                        w.Capability(operation=w.VIDEO_ENCODE, profile_version=1),
                    )

    async def test_controls_bind_both_ends_request_resource_and_tenant(self):
        for request, reply, caller, responder in control_samples():
            service = responder.service
            for bad in (
                replace(caller, service="90nutmegs-studio"),
                replace(caller, tenants=frozenset()),
                replace(caller, audience="other"),
            ):
                with self.subTest(reader=bad), self.assertRaisesRegex(ContractError, "DENIED"):
                    validate_query(request, bad, service, now=NOW)
            for attribute in ("tenant_id", "request_id"):
                wrong = w.ControlReply()
                wrong.CopyFrom(reply)
                setattr(wrong, attribute, str(uuid4()))
                with self.assertRaisesRegex(ContractError, "DENIED"):
                    await inspect_control(
                        FixtureControl(request, wrong, responder),
                        service,
                        request,
                        caller,
                        clock=lambda: NOW,
                    )
            with self.assertRaisesRegex(ContractError, "DENIED"):
                await inspect_control(
                    FixtureControl(request, reply, replace(responder, audience="elsewhere")),
                    service,
                    request,
                    caller,
                    clock=lambda: NOW,
                )
            match reply.WhichOneof("outcome"):
                case "job":
                    reply.job.attempt.attempt_id = str(uuid4())
                case "live":
                    reply.live.broadcast_id = str(uuid4())
                case "object":
                    reply.object.object.revision += 1
                case "capabilities":
                    reply.capabilities.supported[0].operation = w.VIDEO_ENCODE
            with self.assertRaises(ContractError):
                await inspect_control(
                    FixtureControl(request, reply, responder),
                    service,
                    request,
                    caller,
                    clock=lambda: NOW,
                )

    async def test_deadline_error_unavailable_and_no_hidden_retry(self):
        request, reply, caller, responder = next(control_samples())
        reply.error = w.OVER_CAPACITY
        transport = FixtureControl(request, reply, responder)
        with self.assertRaisesRegex(ContractError, "OVER_CAPACITY"):
            await inspect_control(transport, responder.service, request, caller, clock=lambda: NOW)
        self.assertEqual(transport.calls, 1)
        with self.assertRaisesRegex(ContractError, "DEADLINE_EXCEEDED"):
            await inspect_control(
                transport,
                responder.service,
                request,
                caller,
                clock=lambda: NOW + timedelta(seconds=2),
            )
        self.assertEqual(transport.calls, 1)
        failing = AsyncMock()
        failing.inspect.side_effect = ConnectionError("private detail")
        with self.assertRaisesRegex(ContractError, "^UNAVAILABLE$"):
            await inspect_control(failing, responder.service, request, caller, clock=lambda: NOW)

        async def slow(*args, **kwargs):
            await asyncio.sleep(10)

        failing.inspect.side_effect = slow
        request.deadline.FromDatetime(NOW + timedelta(milliseconds=15))
        with self.assertRaisesRegex(ContractError, "^DEADLINE_EXCEEDED$"):
            await inspect_control(failing, responder.service, request, caller, clock=lambda: NOW)
        self.assertEqual(failing.inspect.await_count, 2)

    async def test_event_backpressure_redelivery_and_quarantine(self):
        event = sample("submit")
        peer = credentials(event)
        transport = MemoryTransport(peer, capacity=1)
        with patch("integrations.ports.utcnow", return_value=NOW):
            await publish_event(transport, event, peer)
            with self.assertRaisesRegex(ContractError, "OVER_CAPACITY"):
                await publish_event(transport, event, peer)
        delivery = await transport.receive(peer.audience, timeout=1)
        admitted = decode_event(delivery.frame, delivery.peer, audience=peer.audience, now=NOW)
        await delivery.retry()
        redelivery = await transport.receive(peer.audience, timeout=1)
        self.assertEqual(redelivery.frame, delivery.frame)
        self.assertEqual(
            decode_event(redelivery.frame, redelivery.peer, audience=peer.audience, now=NOW),
            admitted,
        )
        await redelivery.acknowledge()
        with self.assertRaisesRegex(ContractError, "CONFLICT"):
            await redelivery.retry()
        await transport.publish(b"bad", audience=peer.audience, timeout=1)
        bad = await transport.receive(peer.audience, timeout=1)
        with self.assertRaises(ContractError) as raised:
            decode_event(bad.frame, bad.peer, audience=peer.audience, now=NOW)
        await bad.quarantine(raised.exception.code)
        self.assertEqual(transport.quarantined, [w.BAD_INPUT])
        self.assertIsNone(await transport.receive(peer.audience, timeout=1))
        with patch("integrations.ports.utcnow", return_value=instant(event.job_submitted.deadline)):
            with self.assertRaisesRegex(ContractError, "DEADLINE_EXCEEDED"):
                await publish_event(transport, event, peer)


class CommandTests(IsolatedAsyncioTestCase):
    def samples(self):
        for pair in json.loads((EXAMPLES / "commands.json").read_text()):
            command = json_format.ParseDict(pair["command"], w.ControlCommand())
            reply = json_format.ParseDict(pair["reply"], w.CommandReply())
            op = w.Operation.Name(command.capability.operation).lower()
            reader, service = (
                ("django.media", "storage")
                if command.HasField("storage")
                else ("django.live", "media.plane")
            )
            yield (
                command,
                reply,
                machine(reader, service, f"apply.{op}"),
                machine(service, reader, f"reply.{op}"),
            )

    async def test_all_control_intents_and_scoped_ephemeral_grants(self):
        for command, reply, caller, responder in self.samples():
            fake = FixtureCommands(command, reply, responder)
            actual = await apply_control(
                fake, responder.service, command, caller, clock=lambda: NOW
            )
            self.assertEqual(actual, reply)
            self.assertEqual(fake.calls, 1)
            with self.assertRaisesRegex(ContractError, "DENIED"):
                validate_command(
                    command,
                    replace(caller, scopes=frozenset({"inspect.live"})),
                    responder.service,
                    now=NOW,
                )
            if reply.HasField("grant"):
                reply.grant.expires_at.FromDatetime(NOW + timedelta(minutes=6))
                with self.assertRaisesRegex(ContractError, "DENIED"):
                    await apply_control(fake, responder.service, command, caller, clock=lambda: NOW)
            else:
                reply.grant.value = "unexpected"
                with self.assertRaises(ContractError):
                    await apply_control(fake, responder.service, command, caller, clock=lambda: NOW)
            self.assertNotIn("grant", w.Event.DESCRIPTOR.fields_by_name)

    async def test_command_scope_conflict_response_and_lifetime_limits(self):
        command, reply, caller, responder = next(self.samples())
        fake = FixtureCommands(command, reply, responder)
        command.storage.use = w.READ_STREAM
        with self.assertRaises(ContractError):
            await apply_control(fake, responder.service, command, caller, clock=lambda: NOW)
        command.storage.use = w.WRITE_INGRESS
        command.storage.grant_until.FromDatetime(NOW + timedelta(minutes=6))
        with self.assertRaises(ContractError):
            await apply_control(fake, responder.service, command, caller, clock=lambda: NOW)
        command.storage.grant_until.FromDatetime(NOW + timedelta(minutes=1))
        self.assertEqual(fake.calls, 0)
        reply.error = w.CONFLICT
        with self.assertRaisesRegex(ContractError, "CONFLICT"):
            await apply_control(fake, responder.service, command, caller, clock=lambda: NOW)
        reply.tenant_id = str(uuid4())
        with self.assertRaisesRegex(ContractError, "DENIED"):
            await apply_control(fake, responder.service, command, caller, clock=lambda: NOW)

    def test_storage_and_live_capability_enquiry_cannot_be_dispatched_as_jobs(self):
        query, _, _, _ = next(control_samples())
        for op, reader, service in (
            (w.STORAGE_UPLOAD, "django.media", "storage"),
            (w.LIVE_ADMIT, "django.live", "media.plane"),
        ):
            validate_query(
                query, machine(reader, service, "inspect.capabilities"), service, now=NOW
            )
            cap = w.Capability(operation=op, profile_version=1)
            require_capability(w.Capabilities(supported=[cap]), cap)
            event = sample("submit")
            event.job_submitted.attempt.capability.CopyFrom(cap)
            with self.assertRaisesRegex(ContractError, "UNSUPPORTED"):
                validate_event(event, credentials(event), now=NOW)
