import hashlib
import json
from dataclasses import replace
from uuid import UUID, uuid4

from django.core.exceptions import PermissionDenied, ValidationError
from django.db import DatabaseError, IntegrityError, connection, transaction
from django.db.migrations.executor import MigrationExecutor
from django.test import TransactionTestCase
from django.utils import timezone

from domains.content.commands import Conflict, EpisodeDraft, Mandate
from domains.content.models import Visibility
from domains.content.services import Target, release
from domains.events.models import QuarantinedMessage
from domains.media.intents import PLATFORM
from domains.media.lifecycle import withdraw
from domains.media.models import Access, Kind, Removal, Role
from domains.media.models import State as MediaState
from domains.media.ports import Format, Upload
from domains.processing.commands import Step, cancel, plan
from domains.processing.models import State
from domains.processing.reconcile import reconcile
from domains.transcripts import editorial, jobs, retention
from domains.transcripts.models import Chapter, Edition, Revision, Segment, Status
from integrations.event_routes import EventRoute
from nutmegs.contracts.v1 import services_pb2 as w
from tests.test_media import AUDIO
from tests.test_processing import ProcessingFixture, deliver, dispatch, result
from tests.test_public_accounts import parallel

CONTENT = {
    "segments": [
        {"start_ms": 0, "end_ms": 400, "text": "Kick-off & <team>", "speaker": "Adé"},
        {"start_ms": 401, "end_ms": 1250, "text": "Goal!"},
    ],
    "chapters": [
        {"start_ms": 0, "end_ms": 400, "title": "Teams"},
        {"start_ms": 400, "end_ms": 1250, "title": "Match"},
    ],
    "captions": True,
}


class TextFixture(ProcessingFixture, TransactionTestCase):
    def setUp(self):
        super().setUp()
        release(self.editor, self.target, rights_ticket=uuid4())
        item = self.make(
            EpisodeDraft(
                self.show.pk,
                "league",
                "League",
                Visibility.PUBLIC,
                duration_ms=1250,
                public_available_at=timezone.now(),
            )
        )
        self.item = release(self.editor, Target.of(item), rights_ticket=uuid4())
        self.target = Target.of(self.item)
        self.source = self.finish(self.issued())
        self.second = Mandate(uuid4(), uuid4(), 8)
        self.publisher = lambda: self.second
        self.profile = jobs.Policy("speech", "model-2", "prompt-1", uuid4(), 120)
        self.port.offers.extend([w.SPEECH_TRANSCRIBE, w.AI_TRANSLATE, w.AI_SUMMARISE])

    def write(self, *, body=CONTENT, tag="en-NG", expected=0, **kwargs):
        return editorial.draft(
            self.editor,
            self.target,
            self.source.pk,
            body=body,
            tag=tag,
            expected=expected,
            **kwargs,
        )

    def publish(self, row, *, approve=True):
        return editorial.decide(
            self.publisher,
            self.target,
            self.source.pk,
            row.pk,
            expected=row.number,
            approve=approve,
        )

    def submit(self, *, key=None, expected=0, track="transcript", tag="en-NG", **kwargs):
        request = jobs.submit(
            self.editor,
            self.target,
            self.source.pk,
            track=track,
            tag=tag,
            expected=expected,
            key=key or uuid4(),
            authorize=lambda *args: self.profile,
            **kwargs,
        )
        self.flow = request.job.workflow
        return request

    def start_text(self, request):
        reconcile(self.flow.pk, self.port)
        service = "processor.speech" if request.track == "transcript" else "processor.ai"
        return dispatch(EventRoute("django.jobs", service, PLATFORM))

    def artifact(self, request, command, content=CONTENT, **changes):
        payload = {
            "schema": "timed-text.v1",
            "provider": request.provider,
            "model": request.model,
            "prompt": request.prompt,
            "language": request.language,
            "track": request.track,
            "canonical": str(request.canonical_id) if request.canonical_id else None,
            "source": str(request.source_id),
            "job": str(request.job_id),
            "content": content,
            "cost_micros": 80,
            **changes,
        }
        raw = json.dumps(payload).encode()
        spec = Upload(
            Kind.DOCUMENT,
            Role.TRANSCRIPT,
            Access.PRIVATE,
            "application/json",
            len(raw),
            hashlib.sha256(raw).hexdigest(),
            self.source.pk,
        )
        output = self.finish(self.issue_destination(command, spec, Format("json", "")))
        kind = w.DOCUMENT if request.track == "summary" else w.TRANSCRIPT
        event = result(command, version=output, kind=kind)
        event.job_result.build_id = str(self.profile.build)
        return raw, event, output

    def apply(self, request, event, raw):
        return jobs.apply(
            self.editor,
            self.target,
            request.pk,
            UUID(event.aggregate_id),
            raw,
            authorize=lambda *args: self.profile,
        )


class EditorialTests(TextFixture):
    def test_language_timing_structure_and_duration(self):
        for tag in ("", "EN", "en_ng", "yo-latn", "en-US-extra", "en\n"):
            with self.assertRaises(ValidationError):
                self.write(tag=tag)
        for change in [
            {"segments": []},
            {"provider": "arbitrary"},
            {"captions": "yes"},
            {"segments": [{"start_ms": 0, "end_ms": 1, "text": "\x00"}]},
            {"segments": [dict(CONTENT["segments"][0], start_ms=False)]},
            {"segments": [dict(CONTENT["segments"][0], end_ms=1251)]},
            {"segments": [dict(CONTENT["segments"][0], end_ms=0)]},
            {"segments": list(reversed(CONTENT["segments"]))},
            {"chapters": [CONTENT["chapters"][0]] * 2},
        ]:
            with self.assertRaises(ValidationError):
                self.write(body=CONTENT | change)
        self.assertFalse(Revision.objects.exists())
        row = self.write(tag="yo-Latn-NG")
        self.assertEqual(row.duration_ms, 1250)
        self.assertEqual(
            list(Chapter.objects.order_by("position").values_list("title", flat=True)),
            ["Teams", "Match"],
        )
        self.assertEqual(Segment.objects.get(position=0).speaker, "Adé")

    def test_review_reject_self_approval_and_atomic_correction(self):
        first = self.write()
        with self.assertRaises(PermissionDenied):
            editorial.decide(
                self.editor, self.target, self.source.pk, first.pk, expected=1, approve=True
            )
        self.assertEqual(self.publish(first, approve=False), 2)
        first.refresh_from_db()
        self.assertEqual(first.status, Status.RETIRED)
        row = self.write(expected=2)
        self.publish(row)
        changed = self.write(expected=4, previous=row.pk)
        self.assertEqual(Revision.objects.get(status=Status.PUBLISHED).pk, row.pk)
        self.publish(changed)
        self.assertEqual(Revision.objects.get(status=Status.PUBLISHED).pk, changed.pk)
        self.assertEqual(changed.previous_id, row.pk)

    def test_translation_linkage_correction_and_summary_invalidation(self):
        source = self.write()
        self.publish(source)
        args = dict(track="translation", canonical=source.pk)
        with self.assertRaises(ValidationError):
            self.write(expected=2, **args)
        with self.assertRaises(ValidationError):
            self.write(tag="ha", expected=2, body={"segments": CONTENT["segments"][:1]}, **args)
        translation = self.write(tag="ha", expected=2, **args)
        self.publish(translation)
        corrected = self.write(tag="ha", expected=4, previous=translation.pk, **args)
        self.publish(corrected)
        summary = self.write(
            track="summary", expected=6, canonical=source.pk, body={"summary": "A goal."}
        )
        self.publish(summary)
        replacement = self.write(expected=8, previous=source.pk)
        self.publish(replacement)
        self.assertEqual(Revision.objects.filter(status=Status.STALE).count(), 2)
        with self.assertRaisesRegex(Conflict, "stale_transcript"):
            self.write(tag="ha", expected=10, **args)

    def test_new_master_revision_blocks_old_results_and_review(self):
        original = self.write()
        replacement = replace(
            AUDIO, replace_id=self.source.asset_id, expected_revision=self.source.revision
        )
        newer = self.finish(self.issued(replacement))
        self.assertEqual(newer.revision, self.source.revision + 1)
        with self.assertRaises(PermissionDenied):
            self.publish(original)
        self.assertEqual(retention.sweep(), (1, 0))
        self.assertFalse(Segment.objects.exists())
        self.source = newer
        row = self.write(expected=1)
        self.publish(row)
        self.assertEqual(Revision.objects.get(status=Status.PUBLISHED).source, newer)

    def test_independent_database_constraints_and_populated_rollback(self):
        row = self.write()
        with self.assertRaises(IntegrityError), transaction.atomic():
            Segment.objects.create(
                revision=row, position=2, start_ms=1200, end_ms=1251, text="Overflow"
            )
        with self.assertRaises(IntegrityError), transaction.atomic():
            Chapter.objects.update(start_ms=1)
        with self.assertRaises(IntegrityError), transaction.atomic():
            Revision.objects.update(language="fr")
        self.publish(row)
        with self.assertRaises(IntegrityError), transaction.atomic():
            Segment.objects.filter(position=0).delete()
        with self.assertRaisesRegex(DatabaseError, "Preserve populated transcript"):
            MigrationExecutor(connection).migrate([("transcripts", None)])
        self.assertEqual(Segment.objects.count(), 2)


class ProcessingTests(TextFixture):
    def test_verified_asr_duplicate_replay_and_human_gate(self):
        key = uuid4()
        request = self.submit(key=key)
        self.assertEqual(self.submit(key=key).pk, request.pk)
        with self.assertRaisesRegex(Conflict, "idempotency_conflict"):
            self.submit(key=key, tag="fr")
        raw, event, output = self.artifact(request, self.start_text(request))
        with self.assertRaises(Conflict):
            self.apply(request, event, raw)
        deliver(event)
        deliver(event)
        with self.assertRaises(ValidationError):
            self.apply(request, event, raw + b"x")
        row = self.apply(request, event, raw)
        self.assertEqual(row.status, Status.DRAFT)
        self.assertEqual(row.attempt.destination_id, output.pk)
        self.assertEqual(self.apply(request, event, raw).pk, row.pk)
        details = editorial.review(self.publisher, self.target, self.source.pk, row.pk)
        self.assertEqual(details["provenance"]["model"], "model-2")
        self.assertEqual(details["provenance"]["cost_micros"], 80)
        self.publish(row)
        self.assertEqual(Revision.objects.count(), 1)

    def test_generic_job_cannot_bypass_text_admission(self):
        with self.assertRaises(ValidationError):
            self.request((Step(w.SPEECH_TRANSCRIBE),))
        with self.assertRaises(IntegrityError), transaction.atomic():
            plan(
                self.editor,
                self.target,
                self.source.pk,
                (Step(w.AI_TRANSLATE),),
                key=uuid4(),
                text_request=uuid4(),
            )
        self.assertFalse(Edition.objects.exists())

    def test_optional_caption_failure_preserves_master(self):
        request = self.submit(optional=True)
        reconcile(self.flow.pk, self.port)
        audio = dispatch()
        deliver(self.success(audio))
        command = self.start_text(request)
        deliver(result(command, state=w.FAILED, failure=w.BAD_INPUT))
        self.assertEqual(self.status().state, "PARTIAL")
        self.source.refresh_from_db()
        self.assertEqual(self.source.state, MediaState.READY)
        self.assertFalse(Revision.objects.exists())
        self.assertFalse(Removal.objects.exists())

    def test_revoked_or_foreign_policy_and_budget(self):
        with self.assertRaises(PermissionDenied):
            jobs.submit(
                self.editor,
                self.target,
                self.source.pk,
                expected=0,
                track="transcript",
                tag="en",
                key=uuid4(),
                authorize=lambda *args: None,
            )
        request = self.submit()
        raw, event, _ = self.artifact(request, self.start_text(request), cost_micros=121)
        deliver(event)
        with self.assertRaises(ValidationError):
            self.apply(request, event, raw)
        self.profile = replace(self.profile, model="other")
        with self.assertRaises(PermissionDenied):
            self.apply(request, event, raw)
        self.assertFalse(Revision.objects.exists())

    def test_late_asr_after_source_withdrawal_and_cancellation(self):
        request = self.submit()
        raw, event, output = self.artifact(request, self.start_text(request))
        withdraw(self.editor, self.target, self.source.pk)
        deliver(event)
        self.assertTrue(QuarantinedMessage.objects.filter(reason="WITHDRAWN").exists())
        request.job.refresh_from_db()
        self.assertEqual(request.job.state, State.CANCELLED)
        with self.assertRaises(PermissionDenied):
            self.apply(request, event, raw)
        self.assertTrue(Removal.objects.filter(version=output).exists())
        self.assertFalse(Revision.objects.exists())

    def test_edit_racing_application_has_one_winner(self):
        request = self.submit()
        raw, event, _ = self.artifact(request, self.start_text(request))
        deliver(event)

        def attempt(action):
            try:
                return action().status
            except Conflict as exc:
                return str(exc)

        self.assertCountEqual(
            parallel(
                lambda: attempt(self.write),
                lambda: attempt(lambda: self.apply(request, event, raw)),
            ),
            ["draft", "stale_version"],
        )
        self.assertEqual(Revision.objects.count(), 1)
        self.assertEqual(Edition.objects.get().version, 1)

    def test_source_removal_scrubs_text_and_retires_result_context(self):
        request = self.submit()
        raw, event, _ = self.artifact(request, self.start_text(request))
        deliver(event)
        source = self.apply(request, event, raw)
        self.publish(source)
        self.publish(self.write(expected=2, tag="ig", track="translation", canonical=source.pk))
        self.publish(
            self.write(
                expected=4, track="summary", canonical=source.pk, body={"summary": "Local text"}
            )
        )
        withdraw(self.editor, self.target, self.source.pk)
        with self.assertRaises(PermissionDenied):
            self.apply(request, event, raw)
        self.assertEqual(retention.sweep(limit=1), (1, 1))
        self.assertTrue(Removal.objects.filter(version_id=source.attempt.destination_id).exists())
        self.assertEqual(retention.sweep(), (2, 0))
        self.assertEqual(retention.sweep(), (0, 0))
        self.assertFalse(Segment.objects.exists())
        self.assertFalse(Chapter.objects.exists())
        self.assertEqual(Revision.objects.filter(status=Status.ERASED, summary="").count(), 3)

    def test_generated_translations_and_summaries_stay_private_until_approved(self):
        source = self.write()
        self.publish(source)
        for expected, tag, track, body in [
            (2, "ar", "translation", CONTENT),
            (4, "en-NG", "summary", {"summary": "A goal."}),
        ]:
            request = self.submit(tag=tag, expected=expected, track=track, canonical=source.pk)
            raw, event, _ = self.artifact(request, self.start_text(request), content=body)
            deliver(event)
            row = self.apply(request, event, raw)
            self.assertEqual(row.status, Status.DRAFT)
            self.assertEqual(row.canonical_id, source.pk)
            self.publish(row)

    def test_verified_bytes_still_need_matching_provenance_and_timestamps(self):
        for overrides in [
            {"language": "fr"},
            {"model": "different"},
            {"canonical": str(uuid4())},
            {"content": {"segments": [dict(CONTENT["segments"][0], end_ms=2000)]}},
        ]:
            request = self.submit()
            raw, event, _ = self.artifact(request, self.start_text(request), **overrides)
            deliver(event)
            with self.assertRaises(ValidationError):
                self.apply(request, event, raw)
        self.assertFalse(Revision.objects.exists())

    def test_superseded_result_is_scrubbed_without_erasing_the_human_edit(self):
        request = self.submit()
        raw, event, output = self.artifact(request, self.start_text(request))
        self.write()
        deliver(event)
        with self.assertRaisesRegex(Conflict, "stale_version"):
            self.apply(request, event, raw)
        self.assertEqual(retention.sweep(), (0, 1))
        self.assertTrue(Removal.objects.filter(version=output).exists())
        self.assertEqual(Revision.objects.get().status, Status.DRAFT)
        self.assertEqual(Segment.objects.count(), 2)

    def test_wrong_build_never_becomes_a_draft(self):
        request = self.submit()
        raw, event, _ = self.artifact(request, self.start_text(request))
        event.job_result.build_id = str(uuid4())
        deliver(event)
        with self.assertRaises(PermissionDenied):
            self.apply(request, event, raw)
        self.assertFalse(Revision.objects.exists())

    def test_explicit_cancel_never_publishes(self):
        request = self.submit()
        cancel(self.editor, self.target, self.flow.pk)
        request.job.refresh_from_db()
        self.assertEqual(request.job.state, State.CANCELLED)
        self.assertFalse(Revision.objects.exists())


class MigrationTests(TransactionTestCase):
    def test_clean_rollback_and_reapply(self):
        leaves = MigrationExecutor(connection).loader.graph.leaf_nodes()
        self.addCleanup(lambda: MigrationExecutor(connection).migrate(leaves))
        MigrationExecutor(connection).migrate([("transcripts", None)])
        self.assertNotIn("transcripts_revision", connection.introspection.table_names())
        MigrationExecutor(connection).migrate(leaves)
        self.assertFalse(Revision.objects.exists())
