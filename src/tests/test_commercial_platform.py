from datetime import timedelta
from unittest.mock import patch
from uuid import uuid4

from django.contrib.auth.models import Group, Permission
from django.core.exceptions import PermissionDenied

from api.v1.commerce import release_platform
from domains.commerce import products
from domains.commerce.authority import Operator, Platform
from domains.commerce.models import Action
from domains.commerce.policy import AccessPolicy, Resource
from domains.commerce.products import Benefit
from domains.content.commands import EpisodeDraft, Mandate, ShowDraft
from domains.content.models import Visibility
from domains.content.services import Target, create_platform, release
from domains.identity.models import StaffAppointment, StaffRole, User
from domains.identity.staff import PREFIX, StaffProof
from tests.test_access import AccessFixture


class PlatformTests(AccessFixture):
    def setUp(self):
        super().setUp()
        self.operator = User.objects.get(pk=self.actor().subject)
        self.operator.is_staff = True
        self.operator.save(update_fields=["is_staff"])
        group, _ = Group.objects.get_or_create(name=PREFIX + StaffRole.BILLING)
        group.permissions.add(Permission.objects.get(codename="staff_billing"))
        self.operator.groups.add(group)
        row = StaffAppointment.objects.create(
            user=self.operator,
            role=StaffRole.BILLING,
            factor_id=1,
            ticket=uuid4(),
            starts_at=self.start,
        )
        self.proof = StaffProof(
            self.operator.pk, row.id, 1, self.now, self.now + timedelta(minutes=5), 17
        )
        self.platform = Operator(None, Platform(self.proof, lambda pk: self.proof))
        self.mandate = Mandate(uuid4(), uuid4(), 1)

    def platform_editor(self):
        return self.mandate

    def create(self, draft):
        return create_platform(self.platform_editor, draft, key=uuid4())

    def test_platform_has_its_own_billing_authority_and_release_path(self):
        show = self.create(ShowDraft("official", "Official", "en"))
        release(self.platform_editor, Target.of(show), rights_ticket=uuid4())
        benefits = (Benefit(Action.STREAM, show.pk),)
        with self.assertRaises(PermissionDenied):
            products.offer(self.platform, "premier", "Premier", benefits, key=uuid4())
        item = self.create(
            EpisodeDraft(
                show.pk,
                "highlights",
                "Highlights",
                Visibility.PLAN,
                premium_available_at=self.start,
            )
        )
        # The normal app suite has no MFA store. Simulate only the reviewed device lookup.
        with patch("domains.identity.staff.reviewed_factor", return_value=True):
            with self.assertRaises(PermissionDenied):
                products.offer(self.platform, "premier", "Premier", benefits, key=uuid4())
            self.operator.user_permissions.add(Permission.objects.get(codename="manage_commerce"))
            plan = products.offer(self.platform, "premier", "Premier", benefits, key=uuid4())
            with self.assertRaises(PermissionDenied):
                products.retire(self.platform, self.fan.id, key=uuid4())
            products.require_plan(self.platform, Target.of(item), plan.pk, key=uuid4())
            self.admin = self.platform
            self.subscribe(plan)
        release_platform(self.platform_editor, Target.of(item), rights_ticket=uuid4())
        resource = Resource(None, show.pk, item.pk)
        self.assertTrue(AccessPolicy.evaluate(self.listener, resource, Action.STREAM).allowed)
        self.proof = None
        with self.assertRaises(PermissionDenied):
            products.retire(self.platform, plan.id, key=uuid4())
