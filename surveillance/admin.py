from django.contrib import admin
from django.contrib.auth.admin import UserAdmin

from .models import AuditLog, Camera, Event, IntegrationDevice, Recording, User


@admin.register(User)
class SentinelUserAdmin(UserAdmin):
    list_display = ("username", "first_name", "last_name", "email", "role", "is_active", "is_staff")
    list_filter = ("role", "is_active", "is_staff")
    fieldsets = UserAdmin.fieldsets + (("Sentinel", {"fields": ("role", "phone", "jabatan")}),)
    add_fieldsets = UserAdmin.add_fieldsets + (("Sentinel", {"fields": ("role", "phone", "jabatan")}),)


@admin.register(Camera)
class CameraAdmin(admin.ModelAdmin):
    list_display = ("code", "name", "device_type", "location", "zone", "status", "is_active", "last_seen")
    list_filter = ("status", "device_type", "stream_type", "is_active")
    search_fields = ("code", "name", "location", "zone")


@admin.register(IntegrationDevice)
class IntegrationDeviceAdmin(admin.ModelAdmin):
    list_display = ("name", "vendor", "host", "port", "channel_count", "last_test_ok", "updated_at")
    search_fields = ("name", "host", "location")
    list_filter = ("vendor", "stream_type")


@admin.register(Recording)
class RecordingAdmin(admin.ModelAdmin):
    list_display = ("camera", "display_title", "started_at", "duration_display", "size_display", "source")
    list_filter = ("source", "camera")
    search_fields = ("title", "camera__code", "camera__name")
    date_hierarchy = "started_at"


@admin.register(Event)
class EventAdmin(admin.ModelAdmin):
    list_display = ("occurred_at", "camera", "event_type", "severity", "acknowledged", "message")
    list_filter = ("event_type", "severity", "acknowledged", "camera")
    search_fields = ("message", "camera__code")
    date_hierarchy = "occurred_at"


@admin.register(AuditLog)
class AuditLogAdmin(admin.ModelAdmin):
    list_display = ("created_at", "username", "action", "target", "ip_address")
    list_filter = ("action",)
    search_fields = ("username", "action", "target", "detail")
    readonly_fields = ("user", "username", "action", "target", "detail", "ip_address", "created_at")
