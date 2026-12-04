from django.db import models


class DeviceGrant(models.Model):
    """One originating central session per grant; the browser cookie stays in Django."""

    window = models.OneToOneField("oidc_toolkit.GrantWindow", on_delete=models.CASCADE)
    device = models.ForeignKey("usersessions.UserSession", on_delete=models.CASCADE)
