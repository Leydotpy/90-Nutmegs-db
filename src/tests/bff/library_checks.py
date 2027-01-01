"""Exercise DJ-15 with the qualified DJ-06F PostgreSQL guest adapter."""

from dataclasses import replace
from hashlib import sha256
from uuid import UUID, uuid4

from django.core.exceptions import PermissionDenied

from domains.library.commands import execute
from domains.library.handoff import merge
from domains.library.ordering import Order
from domains.library.selectors import page
from domains.playback.authority import Binding, Guest, Player
from tests.test_playback import PlaybackFixture

from .guest import bindings
from .models import GuestReference


class GuestLibraryChecks(PlaybackFixture):
    def test_issued_reference_requires_a_live_immutable_owner(self):
        self.token = replace(self.token, scopes=self.token.scopes | {"listener.library"})
        reference = bindings.issue()
        digest = sha256(reference.encode()).hexdigest()
        internal = uuid4()

        def reload(key: UUID) -> Binding | None:
            record = GuestReference.objects.select_for_update().filter(pk=digest).first()
            if record and key == internal:
                return Binding(internal, record.owner_id, record.expires)
            return None

        guest = Guest(internal, reload)
        player = Player(guest, uuid4())
        execute(
            player,
            Order("add_last", self.item.pk),
            expected=page(player, "queue").validator,
            key=uuid4(),
        )
        with self.assertRaises(PermissionDenied):
            merge(self.listener, guest)
        self.assertTrue(bindings.bind(reference, self.buyer))
        self.assertTrue(merge(self.listener, guest))
        self.assertTrue(bindings.bind(reference, self.buyer))
        self.assertFalse(merge(self.listener, guest))
        self.assertFalse(bindings.bind(reference, self.owner.subject))
        with self.assertRaises(PermissionDenied):
            page(player, "queue")
        with self.assertRaises(PermissionDenied):
            merge(self.stranger(), guest)
        result = page(self.phone, "queue")
        self.assertEqual(result.results, [{"episode_id": self.item.pk, "position": 0}])
        self.assertNotIn(reference, str(result))
