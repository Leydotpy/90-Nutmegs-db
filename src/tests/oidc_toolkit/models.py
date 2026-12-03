"""Authorization age belongs to the original sign-in. DOT owns all credentials."""

from django.conf import settings
from django.db import models


class GrantWindow(models.Model):
    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE)
    client = models.ForeignKey("oauth2_provider.Application", on_delete=models.CASCADE)
    issuer = models.URLField()
    code = models.OneToOneField("oauth2_provider.Grant", null=True, on_delete=models.SET_NULL)
    family = models.UUIDField(unique=True, null=True)
    authenticated_at = models.DateTimeField()
    expires_at = models.DateTimeField()


class GlobalLogout(models.Model):
    user = models.OneToOneField(settings.AUTH_USER_MODEL, on_delete=models.CASCADE)
    occurred_at = models.DateTimeField()
