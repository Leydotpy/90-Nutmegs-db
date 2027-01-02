"""Bridge the approved Studio permissions and exact release ticket to text editing."""

from uuid import UUID

from django.core.exceptions import PermissionDenied

from domains.content.commands import Mandate
from domains.content.models import PublicationAudit, State
from domains.content.services import Target
from domains.creators.authority import Capability, Studio, authorize, organization, steward
from domains.creators.models import Decision, Review
from domains.transcripts.authority import StudioBinding


def studio_editor(studio: Studio, tenant: UUID) -> StudioBinding:
    def confirm(target: Target, source: UUID, publish: bool) -> Mandate:
        assignment = steward(tenant, target.show_id)
        grant = authorize(
            studio, organization(tenant), Capability.PUBLISH if publish else Capability.EDIT
        )
        tickets = PublicationAudit.objects.filter(
            revision__kind="episode",
            revision__object_id=target.object_id,
            revision__show_id=target.show_id,
            revision__version=target.version,
            revision__status=State.PUBLISHED,
        ).values("rights_ticket")
        if not Review.objects.filter(
            organization_id=tenant,
            stewardship_version=assignment.version,
            draft__object_id=target.object_id,
            draft__kind="episode",
            registration_id=source,
            decision=Decision.APPROVED,
            rights_ticket__in=tickets,
        ).exists():
            raise PermissionDenied
        return grant

    return StudioBinding(tenant, confirm)
