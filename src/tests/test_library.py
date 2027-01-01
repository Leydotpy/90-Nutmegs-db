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

from domains.commerce.models import Subscription
from domains.content.commands import Conflict
from domains.content.models import Episode
from domains.football import facts
from domains.library import collections, intent, selectors
from domains.library.commands import execute, purge_expired
from domains.library.handoff import merge
from domains.library.models import (
    Bookmark,
    DownloadIntent,
    Folder,
    Follow,
    InboxItem,
    Playlist,
    PlaylistItem,
    Queue,
    QueueItem,
    Receipt,
)
from domains.library.ordering import Order
from domains.playback.authority import Player
from domains.playback.models import PlaybackProgress
from tests.test_football import ingest
from tests.test_playback import PlaybackFixture
from tests.test_public_accounts import parallel


class LibraryFixture(PlaybackFixture):
    def setUp(self):
        super().setUp()
        self.token = replace(self.token, scopes=self.token.scopes | {"listener.library"})
        self.other_player = Player(self.stranger(), uuid4())
        self.first = self.item.pk

    def page(self, collection="queue", player=None, **kwargs):
        return selectors.page(player or self.phone, collection, **kwargs)

    def change(self, command, player=None, *, tag=None, key=None):
        return execute(
            player or self.phone,
            command,
            expected=tag or self.page(player=player).validator,
            key=key or uuid4(),
        )

    def ids(self, player=None, playlist=None):
        result = (
            self.page("items", player, playlist=playlist) if playlist else self.page(player=player)
        )
        return [item["episode_id"] for item in result.results]

    def next_episode(self, slug="second"):
        return self.publish(self.episode(self.channel, slug)).pk


class QueueTests(LibraryFixture):
    def test_command_order_deduplication_and_no_playback_side_effect(self):
        a, b, c = self.first, self.next_episode(), self.next_episode("third")
        self.change(Order("add_last", a))
        self.change(Order("add_last", b))
        before = self.page().validator
        self.assertEqual(self.change(Order("add_last", a)).validator, before)
        self.change(Order("play_next", c))
        self.assertEqual(self.ids(), [a, c, b])
        self.change(Order("play_now", b))
        self.assertEqual(self.ids(), [b, a, c])
        self.change(Order("move", c, 0))
        self.assertEqual(self.ids(), [c, b, a])
        self.change(Order("remove", b))
        self.assertEqual(self.ids(), [c, a])
        self.change(Order("replace", episodes=(a, b, a, c)))
        self.assertEqual(self.ids(), [a, b, c])
        self.assertEqual([r["position"] for r in self.page().results], [0, 1, 2])
        self.change(Order("clear"))
        self.assertEqual(self.ids(), [])
        self.assertFalse(PlaybackProgress.objects.exists())
        self.assertFalse(Playlist.objects.exists())

    def test_shuffle_retry_and_conflicting_body_do_not_apply_twice(self):
        pair = (self.first, self.next_episode())
        tag = self.change(Order("replace", episodes=pair)).validator
        key = uuid4()
        original = self.change(Order("shuffle"), key=key, tag=tag)
        self.assertEqual(self.ids(), list(reversed(pair)))
        self.assertEqual(self.change(Order("shuffle"), key=key, tag=tag), original)
        with self.assertRaisesRegex(Conflict, "idempotency_conflict"):
            self.change(Order("clear"), key=key, tag=tag)
        latest = self.change(Order("clear"))
        replay = self.change(Order("shuffle"), key=key, tag=tag)
        self.assertEqual(replay.version, original.version)
        self.assertEqual(replay.validator, latest.validator)
        self.assertFalse(self.ids())

    def test_concurrent_insert_reorder_and_same_key(self):
        a, b = self.first, self.next_episode()
        tag = self.page().validator

        def submit(command, key=None):
            try:
                return self.change(command, tag=tag, key=key).version
            except Conflict as exc:
                return str(exc)

        results = parallel(
            lambda: submit(Order("add_last", a)), lambda: submit(Order("add_last", b))
        )
        self.assertCountEqual(results, [2, "stale_version"])
        self.assertEqual(len(self.ids()), 1)
        tag = self.change(Order("replace", episodes=(a, b))).validator
        results = parallel(lambda: submit(Order("move", a, 1)), lambda: submit(Order("move", b, 0)))
        self.assertCountEqual(results, [4, "stale_version"])
        self.assertEqual(self.ids(), [b, a])
        tag, key = self.page().validator, uuid4()

        def retry():
            return submit(Order("shuffle"), key)

        self.assertEqual(parallel(retry, retry), [5, 5])
        self.assertEqual(self.ids(), [a, b])

    def test_strict_commands_and_unavailable_metadata(self):
        for command in (
            Order("unknown"),
            Order("move", self.first),
            Order("clear", self.first),
            Order("add_last"),
            Order("replace", episodes=(self.first,) * 501),
        ):
            with self.assertRaises(ValidationError):
                self.change(command)
        with self.assertRaisesRegex(Conflict, "invalid_transition"):
            self.change(Order("remove", self.first))
        premium = self.publish(self.draft())
        with self.assertRaises(PermissionDenied):
            self.change(Order("replace", episodes=(self.first, premium.pk)))
        self.assertFalse(self.ids())
        self.change(Order("add_last", self.first))
        Episode.objects.filter(pk=self.first).update(
            status="archived", published_at=None, version=self.item.version + 1
        )
        self.assertEqual(self.ids(), [None])
        self.change(Order("clear"))
        self.assertFalse(self.ids())

    def test_keyset_scope_expiry_and_order_change(self):
        second = self.next_episode()
        self.change(Order("replace", episodes=(self.first, second)))
        with CaptureQueriesContext(connection) as queries:
            cursor = self.page(size=1).next_cursor
        self.assertLessEqual(len(queries), 10)
        self.assertEqual(self.page(player=self.tv, cursor=cursor).results[0]["episode_id"], second)
        for options in [
            {"cursor": cursor + "x"},
            {"cursor": cursor, "player": self.other_player},
            {"cursor": cursor, "collection": "inbox"},
            {"size": True},
            {"size": 101},
        ]:
            with self.assertRaises(ValidationError):
                self.page(**options)
        with patch("django.core.signing.time.time", return_value=timezone.now().timestamp() + 901):
            with self.assertRaisesRegex(ValidationError, "invalid_cursor"):
                self.page(cursor=cursor)
        self.change(Order("move", second, 0))
        with self.assertRaisesRegex(Conflict, "collection_changed"):
            self.page(cursor=cursor)

    def test_scopes_and_revocation_are_rechecked_on_retry(self):
        key, tag = uuid4(), self.page().validator
        self.change(Order("add_last", self.first), key=key, tag=tag)
        for token in [
            replace(self.token, client="90nutmegs-studio"),
            replace(self.token, scopes=self.token.scopes - {"listener.library"}),
            replace(self.token, expires_at=timezone.now()),
        ]:
            with patch.object(self, "token", token), self.assertRaises(PermissionDenied):
                self.change(Order("add_last", self.first), key=key, tag=tag)
        with self.assertRaisesRegex(Conflict, "stale_version"):
            self.change(Order("clear"), self.other_player, tag=tag)
        self.assertFalse(self.ids(self.other_player))

    def test_sql_constraints_and_populated_rollback(self):
        self.change(Order("add_last", self.first))
        owner = Queue.objects.get()
        with self.assertRaises(IntegrityError), transaction.atomic():
            Queue.objects.create()
        with self.assertRaises(IntegrityError), transaction.atomic():
            Queue.objects.filter(pk=owner.pk).update(user_id=self.owner.subject, version=3)
        with self.assertRaises(IntegrityError), transaction.atomic():
            QueueItem.objects.create(owner=owner, episode=self.item, position=1)
        second = self.next_episode()
        with self.assertRaises(IntegrityError), transaction.atomic():
            QueueItem.objects.create(owner=owner, episode_id=second, position=0)
        with self.assertRaisesRegex(DatabaseError, "Preserve populated library"):
            MigrationExecutor(connection).migrate([("library", None)])
        self.assertEqual(self.ids(), [self.first])


class LibraryTests(LibraryFixture):
    def test_private_folders_and_atomic_playlist_moves(self):
        folder = self.change(collections.CreateFolder("Away")).resource
        left = self.change(collections.CreatePlaylist("Left", "manual", folder)).resource
        right = self.change(collections.CreatePlaylist("Right", "manual")).resource
        self.change(Order("add_last", self.first, playlist=left))
        self.assertEqual(self.page("playlists", folder=folder).results[0]["id"], left)
        self.assertFalse(self.page("playlists", self.other_player).results)
        for command in (
            collections.FilePlaylist(left, None),
            collections.CreatePlaylist("Private", "manual", folder),
            collections.DeleteCollection("folder", folder),
            Order("clear", playlist=left),
            collections.Transfer(left, right, self.first, 0),
        ):
            with self.assertRaises(PermissionDenied):
                self.change(command, self.other_player)
        with self.assertRaises(PermissionDenied):
            self.page("playlists", self.other_player, folder=folder)
        with self.assertRaises(PermissionDenied):
            self.ids(self.other_player, left)
        other = self.change(collections.CreateFolder("Foreign"), self.other_player).resource
        with self.assertRaises(PermissionDenied):
            self.change(collections.FilePlaylist(left, other))
        with self.assertRaises(IntegrityError), transaction.atomic():
            Playlist.objects.filter(pk=left).update(folder_id=other)

        move = collections.Transfer(left, right, self.first, 0)
        original = collections.store

        def fail_destination(parent, ids):
            if parent.pk == right:
                raise RuntimeError
            original(parent, ids)

        with patch.object(collections, "store", fail_destination), self.assertRaises(RuntimeError):
            self.change(move)
        self.assertEqual(self.ids(playlist=left), [self.first])
        self.change(move)
        self.assertEqual(self.ids(playlist=left), [])
        self.assertEqual(self.ids(playlist=right), [self.first])
        self.change(collections.FilePlaylist(right, folder))
        self.change(collections.DeleteCollection("folder", folder))
        self.assertIsNone(Playlist.objects.get(pk=right).folder_id)
        self.change(collections.DeleteCollection("playlist", left))
        self.assertFalse(self.ids())

    def test_smart_queries_are_typed_bounded_and_deterministic(self):
        for rules in (
            {},
            {"show__title": "x"},
            {"within_days": 1000},
            {"followed": 1},
            {"sort": "?"},
            {"show": {}},
            {"played": {"sql": "arbitrary"}},
        ):
            with self.assertRaises(ValidationError):
                self.change(collections.CreatePlaylist("Invalid", "smart", rules=rules))
        second = self.next_episode()
        self.change(intent.FollowShow(self.channel.pk, True))
        rules = {
            "followed": True,
            "played": False,
            "within_days": 7,
            "sort": "oldest",
            "show": str(self.channel.pk),
            "max_duration_ms": 1500,
        }
        pk = self.change(collections.CreatePlaylist("Recent", "smart", rules=rules)).resource
        self.assertEqual(self.ids(playlist=pk), [self.first, second])
        with CaptureQueriesContext(connection) as queries:
            first = self.page("items", playlist=pk, size=1)
        self.assertLessEqual(len(queries), 16)
        self.assertEqual(
            self.page("items", playlist=pk, cursor=first.next_cursor).results[0]["episode_id"],
            second,
        )
        self.assertFalse(PlaylistItem.objects.exists())
        with self.assertRaises(Conflict):
            self.change(Order("add_last", self.first, playlist=pk))
        with self.assertRaises(IntegrityError), transaction.atomic():
            PlaylistItem.objects.create(playlist_id=pk, episode=self.item, position=0)
        self.send(self.play())
        with self.assertRaisesRegex(Conflict, "collection_changed"):
            self.page("items", playlist=pk, cursor=first.next_cursor)
        self.assertEqual(self.ids(playlist=pk), [second])
        self.change(collections.ReviseRules(pk, {"completed": False, "bookmarked": True}))
        self.assertFalse(self.ids(playlist=pk))
        self.change(intent.SaveBookmark(self.first, 250))
        self.assertEqual(self.ids(playlist=pk), [self.first])
        self.assertEqual(PlaybackProgress.objects.get().position_ms, 500)
        self.assertFalse(self.ids())

    def test_free_follows_inbox_and_bulk_decisions_are_independent(self):
        second = self.next_episode()
        command = intent.FollowShow(self.channel.pk, True)
        self.change(command)
        self.change(command)
        self.assertEqual(Follow.objects.count(), 1)
        self.assertFalse(Subscription.objects.exists())
        self.assertEqual(InboxItem.objects.count(), 2)
        with self.assertRaises(PermissionDenied):
            self.change(intent.MarkInbox((self.first, uuid4()), "archived"))
        self.assertEqual(len(self.page("inbox").results), 2)
        self.change(intent.MarkInbox((self.first, second, second), "archived"))
        self.change(intent.MarkInbox((self.first,), "dismissed"))
        self.change(command)
        self.assertFalse(self.page("inbox").results)
        self.assertEqual(self.page("inbox", state="archived").results[0]["episode_id"], second)
        self.assertEqual(self.page("inbox", state="dismissed").results[0]["episode_id"], self.first)
        self.assertFalse(self.ids())
        self.assertFalse(PlaybackProgress.objects.exists())

    def test_football_follow_uses_typed_canonical_entities(self):
        region = ingest("1", facts.RegionData("East"))
        cup = ingest("1", facts.CompetitionData("Cup", region.pk))
        with self.assertRaises(PermissionDenied):
            self.change(intent.FollowEntity(cup.pk, "team", True))
        self.change(intent.FollowEntity(cup.pk, "competition", True))
        self.change(intent.FollowEntity(cup.pk, "competition", True))
        self.assertEqual(self.page("follows").results[0]["entity_kind"], "competition")
        self.assertFalse(self.page("follows", self.other_player).results)
        self.change(intent.FollowEntity(cup.pk, "competition", False))
        self.assertFalse(Follow.objects.exists())

    def test_new_release_rotates_automatic_selection_without_losing_manual_pin(self):
        rule = intent.FollowShow(self.channel.pk, True, 1)
        self.change(rule)
        self.change(intent.Pin(self.first, True))
        second = self.next_episode()
        self.change(rule)
        self.change(rule)
        self.assertEqual(
            set(DownloadIntent.objects.values_list("episode_id", "automatic", "pinned")),
            {(self.first, False, True), (second, True, False)},
        )
        self.assertEqual(InboxItem.objects.count(), 2)
        self.assertFalse(self.ids())

    def test_pins_and_policy_survive_rule_removal(self):
        second = self.next_episode()
        command = intent.FollowShow(self.channel.pk, True, 2)
        self.change(command)
        self.change(command)
        self.change(intent.Pin(second, True))
        self.assertEqual(DownloadIntent.objects.count(), 2)
        self.change(intent.FollowShow(self.channel.pk, False))
        self.assertEqual(
            self.page("downloads").results,
            [{"episode_id": second, "automatic": False, "pinned": True}],
        )
        self.change(intent.Preferences(False, True, 1024))
        self.assertEqual(selectors.policy(self.phone)[0]["storage_mb"], 1024)
        self.assertEqual(selectors.policy(self.other_player)[0]["storage_mb"], 512)
        self.change(intent.Pin(second, False))
        self.assertFalse(DownloadIntent.objects.exists())
        self.assertFalse(self.ids())

    def test_bookmark_privacy_and_position_bounds(self):
        with self.assertRaises(ValidationError):
            self.change(intent.SaveBookmark(self.first, 1251))
        mark = self.change(intent.SaveBookmark(self.first, 123, "minute")).resource
        self.assertEqual(self.page("bookmarks").results[0]["note"], "minute")
        self.assertFalse(self.page("bookmarks", self.other_player).results)
        with self.assertRaises(PermissionDenied):
            self.change(intent.DeleteBookmark(mark), self.other_player)
        self.change(intent.DeleteBookmark(mark))
        self.assertFalse(Bookmark.objects.exists())
        self.assertFalse(PlaybackProgress.objects.exists())


class HandoffTests(LibraryFixture):
    def test_duplicate_merge_during_outage_preserves_order_progress_and_pins(self):
        second, third = self.next_episode(), self.next_episode("third")
        self.change(Order("replace", episodes=(second, self.first)))
        self.change(intent.FollowShow(self.channel.pk, True))
        self.change(intent.MarkInbox((self.first,), "dismissed"))
        anon = self.anonymous
        self.change(Order("replace", episodes=(third, self.first, second)), anon)
        self.change(intent.FollowShow(self.channel.pk, True, 3), anon)
        self.change(intent.Pin(second, True), anon)
        self.change(intent.SaveBookmark(self.first, 175, "guest"), anon)
        folder = self.change(collections.CreateFolder("Keep"), anon).resource
        playlist = self.change(collections.CreatePlaylist("List", "manual", folder), anon).resource
        self.change(Order("add_last", second, playlist=playlist), anon)
        self.send(self.play(player=anon), 350, player=anon)
        active = self.send(self.play(), 200)
        old = self.page().validator
        outage = replace(self.phone, describe=lambda programme: None)
        with self.assertRaises(PermissionDenied):
            self.play(player=outage, programme=uuid4(), previous=active.token)
        self.binding = replace(self.binding, owner=self.buyer)

        def claim():
            return merge(outage.viewer, self.guest)

        self.assertCountEqual(parallel(claim, claim), [True, False])
        self.assertFalse(claim())
        self.assertEqual(self.ids(outage), [second, self.first, third])
        self.assertEqual(self.ids(playlist=playlist), [second])
        self.assertEqual(Folder.objects.get().owner.user_id, self.buyer)
        self.assertEqual(Bookmark.objects.get().note, "guest")
        self.assertTrue(DownloadIntent.objects.get().pinned)
        self.assertEqual(Follow.objects.get().newest, 0)
        self.assertEqual(InboxItem.objects.get(episode=self.item).state, "dismissed")
        self.assertEqual(PlaybackProgress.objects.get().position_ms, 200)
        self.assertFalse(Receipt.objects.filter(owner__guest__isnull=False).exists())
        with self.assertRaisesRegex(Conflict, "stale_version"):
            self.change(Order("clear"), tag=old)
        self.send(active, 900)
        self.assertEqual(self.ids(outage), [second, self.first, third])
        self.assertEqual(PlaybackProgress.objects.get().position_ms, 900)

    def test_login_versus_account_edit_serializes_without_lost_items(self):
        second = self.next_episode()
        self.change(Order("add_last", second), self.anonymous)
        tag = self.page().validator
        self.binding = replace(self.binding, owner=self.buyer)

        def insert():
            try:
                return self.change(Order("add_last", self.first), tag=tag).version
            except Conflict as exc:
                return str(exc)

        edited, merged = parallel(insert, lambda: merge(self.listener, self.guest))
        self.assertTrue(merged)
        if edited == "stale_version":
            self.assertEqual(self.ids(), [second])
            self.change(Order("add_last", self.first))
            self.assertEqual(self.ids(), [second, self.first])
        else:
            self.assertEqual(self.ids(), [self.first, second])

    def test_late_failure_rolls_back_and_receipt_rejects_other_owner(self):
        self.change(Order("add_last", self.first), self.anonymous)
        with self.assertRaises(PermissionDenied):
            merge(self.listener, self.guest)
        self.binding = replace(self.binding, owner=self.buyer)
        restricted = replace(self.token, scopes=frozenset({"listener.library"}))
        with patch.object(self, "token", restricted), self.assertRaises(PermissionDenied):
            merge(self.listener, self.guest)
        self.assertFalse(self.ids())
        self.assertIsNone(Queue.objects.get(guest=self.binding.guest).merged_into_id)
        self.assertTrue(merge(self.listener, self.guest))
        self.binding = replace(self.binding, owner=self.owner.subject)
        with self.assertRaises(PermissionDenied):
            merge(self.other_player.viewer, self.guest)
        self.binding = replace(self.binding, owner=None)
        with self.assertRaises(PermissionDenied):
            self.page(player=self.anonymous)
        self.assertEqual(self.ids(), [self.first])

    def test_new_guest_show_keeps_automatic_intent_and_account_policy_wins(self):
        self.change(intent.FollowShow(self.channel.pk, True, 1), self.anonymous)
        self.change(intent.Preferences(False, False, 512), self.anonymous)
        self.change(intent.Preferences(True, True, 128))
        self.change(intent.Pin(self.first, True))
        self.binding = replace(self.binding, owner=self.buyer)
        self.assertTrue(merge(self.listener, self.guest))
        self.assertEqual(selectors.policy(self.phone)[0]["storage_mb"], 128)
        row = DownloadIntent.objects.get()
        self.assertTrue(row.pinned and row.automatic)
        self.assertEqual(Follow.objects.get().owner.user_id, self.buyer)
        self.assertEqual(self.page("inbox").results[0]["episode_id"], self.first)

    def test_expiry_purge_and_changed_proof(self):
        self.change(Order("add_last", self.first), self.anonymous)
        self.change(Order("add_last", self.first))
        self.binding = replace(self.binding, expires=self.binding.expires + timedelta(minutes=5))
        with self.assertRaises(PermissionDenied):
            self.page(player=self.anonymous)
        with patch("django.utils.timezone.now", return_value=self.now + timedelta(days=2)):
            with self.assertRaises(PermissionDenied):
                self.page(player=self.anonymous)
            self.assertEqual(purge_expired(), (1, 1))
        self.assertEqual(self.ids(), [self.first])


class LibraryMigrationTests(TransactionTestCase):
    def test_empty_rollback_and_reapply(self):
        leaves = MigrationExecutor(connection).loader.graph.leaf_nodes()
        self.addCleanup(lambda: MigrationExecutor(connection).migrate(leaves))
        MigrationExecutor(connection).migrate([("library", None)])
        self.assertNotIn("library_queue", connection.introspection.table_names())
        MigrationExecutor(connection).migrate(leaves)
        self.assertFalse(Queue.objects.exists())
