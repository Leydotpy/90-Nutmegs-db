from django.conf import settings
from django.db import models


class AdminProof(models.Model):
    window = models.OneToOneField("oidc_toolkit.GrantWindow", on_delete=models.CASCADE)
    appointment = models.ForeignKey(
        "identity.StaffAppointment", null=True, on_delete=models.CASCADE
    )
    proved_at = models.DateTimeField(null=True)
    factor = models.ForeignKey("mfa.Authenticator", on_delete=models.CASCADE)


class GuestReference(models.Model):
    digest = models.CharField(max_length=64, primary_key=True)
    expires = models.DateTimeField()
    owner = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, on_delete=models.CASCADE)
