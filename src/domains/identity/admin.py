"""A read-only Django administration site wired exclusively to the staff issuer."""

from allauth.socialaccount.models import SocialAccount, SocialApp, SocialToken
from django.contrib import admin
from django.http import HttpResponseForbidden
from django.views.decorators.http import require_safe

from .models import StaffAudit


class AuditAdmin(admin.ModelAdmin):
    list_display = ("created_at", "action", "actor_id", "subject_id", "ticket")
    fields = readonly_fields = (
        "created_at",
        "action",
        "role",
        "actor_id",
        "subject_id",
        "ticket",
        "request_id",
        "correlation_id",
    )
    list_per_page = 25
    actions = None

    def has_view_permission(self, request, obj=None):
        return self.admin_site.has_permission(request)

    def has_module_permission(self, request):
        return self.admin_site.has_permission(request)

    def has_add_permission(self, request):
        return False

    def has_change_permission(self, request, obj=None):
        return False

    def has_delete_permission(self, request, obj=None):
        return False


class StaffAuditSite(admin.AdminSite):
    site_header = "90nutmegs staff audit"
    site_url = None

    def __init__(self, authorize):
        super().__init__(name="staff_audit")
        self.authorize = authorize
        self.register(StaffAudit, AuditAdmin)

    def has_permission(self, request):
        if request.method not in {"GET", "HEAD"}:
            return False
        if not hasattr(request, "_staff_audit_access"):
            request._staff_audit_access = self.authorize(request)
        return request._staff_audit_access

    def admin_view(self, view, cacheable=False):
        return require_safe(super().admin_view(view, cacheable))

    def login(self, request, *args, **kwargs):
        return HttpResponseForbidden()

    logout = password_change = password_change_done = login


# Keep the ambient vendor registry clear of upstream credentials even while unmounted.
admin.site.unregister((SocialApp, SocialToken, SocialAccount))
