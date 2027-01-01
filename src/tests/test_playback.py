from dataclasses import replace
from datetime import timedelta
from unittest.mock import patch
from uuid import uuid4

from django.core.exceptions import PermissionDenied, ValidationError
from django.db import DatabaseError, IntegrityError, connection, transaction
from django.db.migrations.executor import MigrationExecutor
from django.test import TransactionTestCase
from django.test.utils import CaptureQueriesContext
from django.utils import timezone

from api.v1.playback import legacy_checkpoint
from domains.commerce.memberships import apply_period
from domains.commerce.models import Action
from domains.commerce.policy import Listener
from domains.content.commands import Conflict
from domains.playback import preferences, sessions
from domains.playback.authority import Binding, Descriptor, Guest, Player
from domains.playback.history import continuing, merge, purge_expired
from domains.playback.models import (
    ListenerHistory,
    ListeningSession,
    PlaybackDevice,
    PlaybackProgress,
    State,
)
from domains.playback.sessions import Event
from tests.test_access import AccessFixture
from tests.test_public_accounts import parallel


class PlaybackFixture(AccessFixture):
    def setUp(self):
        super().setUp()
        self.token = replace(self.token, scopes=self.token.scopes | {"listener.progress"})
        self.phone = Player(self.listener, uuid4())
        self.tv = Player(self.listener, uuid4())
        self.item = self.publish(self.episode(self.channel, "opening"))
        self.binding = Binding(uuid4(), None, self.now + timedelta(hours=1))
        self.guest = Guest(self.binding.guest, lambda key: self.binding)
        self.anonymous = Player(self.guest, uuid4())

    def play(self, *, player=None, item=None, **kwargs):
        kwargs.setdefault("key", uuid4())
        return sessions.start(player or self.phone, (item or self.item).pk, **kwargs)

    def send(self, snapshot, position=500, event=Event.SEEK, *, player=None, sequence=None):
        return sessions.checkpoint(
            player or self.phone,
            snapshot.episode,
            snapshot.token,
            sequence if sequence is not None else snapshot.sequence + 1,
            event,
            position,
        )

    def stranger(self):
        token = replace(self.token, subject=self.owner.subject, grant=uuid4())
        return Listener(token.subject, token.grant, token.audience, lambda key: token)


class PlaybackTests(PlaybackFixture):
    def test_start_retry_and_conflicting_intent(self):
        key = uuid4()
        first = self.play(key=key)
        self.assertEqual(self.play(key=key), first)
        with self.assertRaisesRegex(Conflict, "idempotency_conflict"):
            self.play(key=key, rate_milli=1250)
        self.assertEqual(PlaybackProgress.objects.count(), 1)
        self.assertEqual(ListeningSession.objects.count(), 1)

    def test_concurrent_first_devices_have_one_winner(self):
        def begin(player):
            try:
                return self.play(player=player).session
            except Conflict as exc:
                return str(exc)

        results = parallel(lambda: begin(self.tv), lambda: begin(self.phone))
        self.assertCountEqual(results, ["precondition_required", ListeningSession.objects.get().pk])
        self.assertEqual(PlaybackProgress.objects.count(), 1)

    def test_concurrent_updates_and_handoff_preserve_one_position(self):
        first = self.play()

        def write(position):
            try:
                return self.send(first, position).position_ms
            except Conflict as exc:
                return str(exc)

        results = parallel(lambda: write(500), lambda: write(800))
        self.assertIn("stale_version", results)
        current = sessions.active(self.tv)
        self.assertIn(current.position_ms, results)
        with self.assertRaisesRegex(Conflict, "stale_version"):
            self.play(player=self.tv, previous=first.token)
        handoff = self.play(player=self.tv, previous=current.token)
        self.assertEqual(handoff.position_ms, current.position_ms)
        with self.assertRaises(Conflict):
            self.send(current, 25)
        self.assertEqual(PlaybackProgress.objects.get().position_ms, handoff.position_ms)
        self.assertEqual(ListeningSession.objects.filter(state=State.PLAYING).count(), 1)

    def test_updates_require_exact_device_episode_session_and_sequence(self):
        first = self.play()
        with self.assertRaises(PermissionDenied):
            self.send(first, player=self.tv)
        with self.assertRaises(PermissionDenied):
            self.send(first, player=Player(self.stranger(), self.phone.installation))
        with self.assertRaises(PermissionDenied):
            self.send(replace(first, episode=uuid4()))
        with self.assertRaisesRegex(Conflict, "stale_version"):
            self.send(first, sequence=2)
        self.assertEqual(sessions.active(self.phone), first)

    def test_guest_public_only_and_no_token_downgrade(self):
        self.play(player=self.anonymous)
        paid = self.publish(self.draft())
        with self.assertRaises(PermissionDenied):
            self.play(player=self.anonymous, item=paid)
        for invalid in (
            {"client": "studio"},
            {"audience": "other"},
            {"scopes": frozenset({"listener.stream"})},
            {"scopes": frozenset({"listener.progress"})},
            {"expires_at": self.start},
        ):
            with (
                patch.object(self, "token", replace(self.token, **invalid)),
                self.assertRaises(PermissionDenied),
            ):
                self.play()

    def test_heartbeat_cadence_replay_legacy_seconds_and_bounds(self):
        first = self.play()
        with self.assertRaisesRegex(Conflict, "checkpoint_too_soon"):
            self.send(first, event=Event.HEARTBEAT)
        self.assertEqual(PlaybackProgress.objects.get().version, 1)
        with patch(
            "django.utils.timezone.now", return_value=timezone.now() + timedelta(seconds=20)
        ):
            one = legacy_checkpoint(self.phone, first.episode, first.token, 1, 1)
            self.assertEqual(one, self.send(first, 1000, Event.HEARTBEAT))
        self.assertEqual(one.position_ms, 1000)
        self.assertIsNone(PlaybackProgress.objects.get().completed_at)
        with self.assertRaisesRegex(Conflict, "stale_version"):
            self.send(first, 750)
        for bad in (-1, True, 1.0, "300", 1251, 2**63):
            with self.assertRaises(ValidationError):
                self.send(one, bad)
        self.assertEqual(PlaybackProgress.objects.get().version, 2)

    def test_explicit_rewind_pause_resume_and_restart(self):
        last = self.send(self.play(), 900)
        with self.assertRaisesRegex(Conflict, "implicit_rewind"):
            self.send(last, 100, Event.PAUSE)
        paused = self.send(last, 900, Event.PAUSE)
        self.assertEqual(paused.state, State.PAUSED)
        with self.assertRaisesRegex(Conflict, "invalid_transition"):
            self.send(paused, 920, Event.HEARTBEAT)
        seek = self.send(paused, 100)
        self.assertEqual(seek.state, State.PAUSED)
        resumed = self.send(seek, 100, Event.RESUME)
        self.assertEqual(resumed.state, State.PLAYING)
        self.assertEqual(self.send(resumed, 0, Event.RESTART).position_ms, 0)
        self.assertEqual(PlaybackProgress.objects.get().play_count, 2)

    def test_completion_threshold_requires_event_and_replay_does_not_double_count(self):
        first = self.play()
        with self.assertRaisesRegex(Conflict, "completion_threshold"):
            self.send(first, 1187, Event.COMPLETE)
        near = self.send(first, 1188)
        self.assertEqual(len(continuing(self.phone)["results"]), 1)
        ended = self.send(near, 1188, Event.COMPLETE)
        self.assertEqual(ended, self.send(near, 1188, Event.COMPLETE))
        self.assertFalse(continuing(self.phone)["results"])
        self.assertIsNone(sessions.active(self.phone))
        with self.assertRaisesRegex(Conflict, "restart_required"):
            self.play()
        self.assertEqual(self.play(restart=True).position_ms, 0)
        row = PlaybackProgress.objects.get()
        self.assertEqual(row.play_count, 2)
        self.assertIsNone(row.completed_at)

    def test_expired_lease_cannot_write_and_resumes_after_reconnect(self):
        last = self.send(self.play())
        future = timezone.now() + sessions.LEASE + timedelta(seconds=1)
        self.token = replace(self.token, expires_at=future + timedelta(minutes=1))
        with patch("django.utils.timezone.now", return_value=future):
            with self.assertRaisesRegex(Conflict, "session_expired"):
                self.send(last)
            self.assertIsNone(sessions.active(self.tv))
            self.assertEqual(self.play(player=self.tv).position_ms, 500)

    def test_expired_entitlement_blocks_refresh_handoff_and_continue(self):
        premium = self.publish(self.draft())
        apply_period(self.period(end=timezone.now() + timedelta(minutes=1)))
        first = self.send(self.play(item=premium))
        with patch("django.utils.timezone.now", return_value=timezone.now() + timedelta(minutes=2)):
            with self.assertRaises(PermissionDenied):
                self.send(first)
            with self.assertRaises(PermissionDenied):
                self.play(player=self.tv, item=premium, previous=first.token)
            with self.assertRaises(PermissionDenied):
                sessions.active(self.phone)
            self.assertFalse(continuing(self.phone)["results"])
        self.assertEqual(PlaybackProgress.objects.get().position_ms, 500)

    def test_device_revocation_is_scoped_and_durable(self):
        first = self.play()
        last = self.send(self.play(player=self.tv, previous=first.token), player=self.tv)
        with self.assertRaises(PermissionDenied):
            sessions.revoke(Player(self.stranger(), self.phone.installation), last.device)
        sessions.revoke(self.phone, last.device)
        sessions.revoke(self.phone, last.device)
        with self.assertRaises(PermissionDenied):
            self.send(last, player=self.tv)
        with self.assertRaises(PermissionDenied):
            self.play(player=self.tv)
        with self.assertRaises(PermissionDenied):
            continuing(self.tv)
        self.assertEqual(self.play().position_ms, 500)

    def test_retry_of_closed_lease_cannot_project_a_later_session(self):
        first = self.play()
        with patch("django.utils.timezone.now", return_value=timezone.now()):
            closed = self.send(first, 300, Event.CLOSE)
            self.assertEqual(self.send(first, 300, Event.CLOSE), closed)
            self.send(self.play(), 800)
            with self.assertRaises(Conflict):
                self.send(first, 300, Event.CLOSE)
        self.assertEqual(PlaybackProgress.objects.get().position_ms, 800)

    def test_speed_priority_and_media_time(self):
        settings = preferences.Settings
        preferences.configure(self.listener, settings(1250))
        one = self.send(self.play(), event=Event.CLOSE)
        self.assertEqual(one.rate_milli, 1250)
        preferences.configure(self.listener, settings(1500, 10, 60), for_episode=self.item.pk)
        two = self.play()
        self.assertEqual((two.rate_milli, two.position_ms), (1500, 500))
        explicit = self.play(rate_milli=2000, previous=two.token)
        self.assertEqual((explicit.rate_milli, explicit.position_ms), (2000, 500))
        for bad in (499, 3001, True, 1700.5):
            with self.assertRaises(ValidationError):
                preferences.configure(self.listener, settings(bad))
        with self.assertRaises(ValidationError):
            self.play(rate_milli=4000)

    def test_guest_merge_preserves_account_rewinds_and_closes_guest_devices(self):
        self.send(self.play(), 200)
        first = self.send(self.play(player=self.anonymous), 950, player=self.anonymous)
        other = self.publish(self.episode(self.channel, "second"))
        another = self.play(player=self.anonymous, item=other, previous=first.token)
        self.send(another, 800, player=self.anonymous)
        with self.assertRaises(PermissionDenied):
            merge(self.listener, self.guest)
        self.binding = replace(self.binding, owner=self.buyer)
        self.assertEqual(merge(self.listener, self.guest), 1)
        self.assertEqual(merge(self.listener, self.guest), 0)
        with self.assertRaises(PermissionDenied):
            merge(self.stranger(), self.guest)
        with self.assertRaises(PermissionDenied):
            self.play(player=self.anonymous)
        self.assertEqual(PlaybackDevice.objects.count(), 1)
        rows = PlaybackProgress.objects.filter(history__user_id=self.buyer)
        self.assertEqual(
            dict(rows.values_list("episode_id", "position_ms")), {other.pk: 800, self.item.pk: 200}
        )

    def test_concurrent_guest_merge_and_expiry(self):
        self.send(self.play(player=self.anonymous), player=self.anonymous)
        self.binding = replace(self.binding, owner=self.buyer)

        def consume():
            return merge(self.listener, self.guest)

        self.assertCountEqual(parallel(consume, consume), [0, 1])
        with patch("django.utils.timezone.now", return_value=self.binding.expires):
            with self.assertRaises(PermissionDenied):
                self.play(player=self.anonymous)
            self.assertEqual(purge_expired(), 1)
        self.assertEqual(ListenerHistory.objects.count(), 1)
        self.assertEqual(PlaybackProgress.objects.get().position_ms, 500)

    def test_recent_paging_query_budget_and_owner_bound_cursor(self):
        self.send(self.play(), event=Event.CLOSE)
        other = self.publish(self.episode(self.channel, "second"))
        newest = self.send(self.play(item=other))
        with CaptureQueriesContext(connection) as queries:
            first = continuing(self.phone, limit=1)
        self.assertLessEqual(len(queries), 20)
        cursor = first["next_cursor"]
        self.assertEqual(first["results"][0]["episode"], other.pk)
        page = continuing(self.tv, cursor=cursor, limit=1)
        self.assertEqual(page["results"][0]["episode"], self.item.pk)
        self.assertIsNone(page["next_cursor"])
        with self.assertRaises(ValidationError):
            continuing(self.anonymous, cursor=cursor)
        with self.assertRaises(ValidationError):
            continuing(self.tv, cursor=cursor + "x")
        with self.assertRaises(ValidationError):
            continuing(self.tv, limit=11)
        self.send(newest, 100)
        with self.assertRaisesRegex(Conflict, "collection_changed"):
            continuing(self.phone, cursor=cursor)

    def test_programme_reconnect_seek_and_epoch_do_not_replace_on_demand(self):
        self.send(self.play(), 725, Event.CLOSE)
        self.subscribe(self.offer("live", Action.LIVE))
        gate = self.permit(self.item, Action.LIVE)
        mapping = Descriptor(self.resource(self.item), gate, uuid4(), 1, 10000, 90000, self.end)
        phone = replace(self.phone, describe=lambda key: mapping)
        tv = replace(self.tv, describe=lambda key: mapping)
        start = self.play(player=phone, programme=gate.target)
        forward = self.send(start, 9000, player=phone)
        back = self.send(forward, 2000, player=phone)
        self.assertEqual(back.programme_ms, 12000)
        resumed = self.play(player=tv, previous=back.token, programme=gate.target)
        self.assertEqual(resumed.position_ms, 2000)
        mapping = replace(mapping, offset_ms=13000)
        with self.assertRaisesRegex(Conflict, "stale_mapping"):
            self.play(player=tv, previous=resumed.token, programme=gate.target, restart=True)
        mapping = replace(mapping, revision=2)
        with self.assertRaisesRegex(Conflict, "timeline_changed"):
            self.send(resumed, 500, player=tv)
        mapping = replace(mapping, epoch=uuid4(), offset_ms=50000)
        with self.assertRaisesRegex(Conflict, "timeline_changed"):
            self.play(player=tv, previous=resumed.token, programme=gate.target)
        reset = self.play(player=tv, previous=resumed.token, programme=gate.target, restart=True)
        self.assertEqual(reset.programme_ms, 50000)
        self.assertEqual(continuing(self.phone)["results"][0]["position_ms"], 725)
        self.assertEqual(PlaybackProgress.objects.count(), 2)

    def test_programme_needs_fresh_matching_mapping_and_eligibility(self):
        gate = self.permit(self.item, Action.LIVE)
        mapping = Descriptor(self.resource(self.item), gate, uuid4(), 1, 0, 90000, self.end)
        player = replace(self.phone, describe=lambda key: mapping)
        for source in (self.phone, self.anonymous, player):
            with self.assertRaises(PermissionDenied):
                self.play(player=source, programme=gate.target)
        self.subscribe(self.offer("live", Action.LIVE))
        with self.assertRaises(PermissionDenied):
            self.play(player=player, programme=uuid4())
        mapping = replace(mapping, expires=self.start)
        with self.assertRaises(PermissionDenied):
            self.play(player=player, programme=gate.target)

    def test_database_position_ownership_and_active_session_constraints(self):
        self.play()
        progress = PlaybackProgress.objects.get()
        with self.assertRaises(IntegrityError), transaction.atomic():
            PlaybackProgress.objects.update(version=2, position_ms=1251)
        with self.assertRaises(IntegrityError), transaction.atomic():
            PlaybackProgress.objects.update(version=2, completed_at=self.now)
        with self.assertRaises(IntegrityError), transaction.atomic():
            progress.pk = uuid4()
            progress.save(force_insert=True)
        self.play(player=self.anonymous)
        guest = PlaybackDevice.objects.get(history__guest=self.guest.guest)
        session = ListeningSession.objects.get(history__user_id=self.buyer)
        with self.assertRaises(IntegrityError), transaction.atomic():
            session.pk, session.key, session.device = uuid4(), uuid4(), guest
            session.state = State.STOPPED
            session.save(force_insert=True)
        with self.assertRaisesRegex(DatabaseError, "Preserve populated playback"):
            MigrationExecutor(connection).migrate([("playback", None)])
        self.assertEqual(PlaybackProgress.objects.count(), 2)

    def test_contended_heartbeat_batch_preserves_sequence_and_bounds_queries(self):
        current = self.play()
        now = timezone.now()
        for step in range(1, 9):
            with patch(
                "django.utils.timezone.now", return_value=now + timedelta(seconds=step * 16)
            ):

                def heartbeat():
                    return self.send(current, step * 100, Event.HEARTBEAT)

                responses = parallel(heartbeat, heartbeat, heartbeat, heartbeat)
                self.assertEqual(len(set(responses)), 1)
                current = responses[0]
        self.assertEqual(current.sequence, 8)
        self.assertEqual(PlaybackProgress.objects.get().version, 9)
        with CaptureQueriesContext(connection) as queries:
            self.send(current, 600)
        self.assertLessEqual(len(queries), 25)

    def test_device_inventory_private_and_omits_revoked_installations(self):
        first = self.play()
        last = self.play(player=self.tv, previous=first.token)
        inventory = sessions.devices(self.phone)
        self.assertEqual({d["id"] for d in inventory}, {first.device, last.device})
        self.assertEqual([d["id"] for d in inventory if d["current"]], [first.device])
        self.assertNotIn(str(self.tv.installation), str(inventory))
        self.assertFalse(sessions.devices(Player(self.stranger(), uuid4())))
        sessions.revoke(self.phone, last.device)
        self.assertEqual(len(sessions.devices(self.phone)), 1)


class PlaybackSchemaTests(TransactionTestCase):
    def test_empty_rollback_and_reapply(self):
        leaves = MigrationExecutor(connection).loader.graph.leaf_nodes()
        self.addCleanup(lambda: MigrationExecutor(connection).migrate(leaves))
        MigrationExecutor(connection).migrate([("playback", None)])
        self.assertNotIn("playback_playbackprogress", connection.introspection.table_names())
        MigrationExecutor(connection).migrate(leaves)
        self.assertFalse(PlaybackProgress.objects.exists())
