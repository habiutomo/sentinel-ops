import csv
import json
import mimetypes
import os
import re
from datetime import date, datetime, timedelta

from django.conf import settings
from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.contrib.auth.mixins import LoginRequiredMixin
from django.contrib.auth.views import LoginView, PasswordChangeView
from django.core.exceptions import PermissionDenied
from django.core.paginator import Paginator
from django.db.models import Count, Q, Sum
from django.http import FileResponse, Http404, HttpResponse, JsonResponse, StreamingHttpResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse, reverse_lazy
from django.utils import timezone
from django.utils.http import url_has_allowed_host_and_scheme
from django.views import View
from django.views.decorators.http import require_POST
from django.views.generic import CreateView, DeleteView, ListView, TemplateView, UpdateView

from . import demo
from .forms import (
    CameraForm,
    EventForm,
    IntegrationDeviceForm,
    LoginForm,
    ProfileForm,
    RecordingUploadForm,
    UserCreateForm,
    UserUpdateForm,
)
from .models import AuditLog, Camera, Event, IntegrationDevice, Recording, User
from .permissions import AdminRequiredMixin, OperatorRequiredMixin, role_required
from .services import capture_snapshot_frame, demo_code_from_url, log_action, mark_camera_seen


# ---------------------------------------------------------------------------
# Utilitas
# ---------------------------------------------------------------------------

def parse_date(value, default=None):
    if not value:
        return default
    try:
        return datetime.strptime(value.strip(), "%Y-%m-%d").date()
    except (ValueError, AttributeError):
        return default


def paginate(request, queryset, per_page=12):
    paginator = Paginator(queryset, per_page)
    return paginator.get_page(request.GET.get("page"))


def safe_next(request, fallback):
    nxt = request.POST.get("next") or request.GET.get("next")
    if nxt and url_has_allowed_host_and_scheme(nxt, allowed_hosts={request.get_host()}, require_https=request.is_secure()):
        return nxt
    return fallback


def camera_payload(camera, request=None):
    """Data kamera untuk player JavaScript."""
    snapshot_url = reverse("surveillance:camera_snapshot", args=[camera.pk])
    return {
        "id": camera.pk,
        "code": camera.code,
        "name": camera.name,
        "location": camera.location,
        "zone": camera.zone,
        "device_type": camera.device_type,
        "device_type_label": camera.get_device_type_display(),
        "status": camera.status,
        "status_label": camera.get_status_display(),
        "stream_type": camera.stream_type,
        "stream_url": camera.stream_url,
        "is_demo": camera.is_demo,
        "snapshot_url": snapshot_url,
        "snapshot_interval": camera.snapshot_interval,
        "heartbeat_url": reverse("surveillance:camera_heartbeat", args=[camera.pk]),
        "detail_url": camera.get_absolute_url(),
        "needs_relay": camera.needs_relay,
        "latitude": camera.latitude,
        "longitude": camera.longitude,
        "battery_percent": camera.battery_percent,
        "signal_percent": camera.signal_percent,
    }


def probe_video_duration(path):
    try:
        import cv2

        cap = cv2.VideoCapture(path)
        if not cap.isOpened():
            return 0
        fps = cap.get(cv2.CAP_PROP_FPS) or 0
        frames = cap.get(cv2.CAP_PROP_FRAME_COUNT) or 0
        cap.release()
        if fps > 0 and frames > 0:
            return int(round(frames / fps))
    except Exception:  # noqa: BLE001
        pass
    return 0


# ---------------------------------------------------------------------------
# Autentikasi
# ---------------------------------------------------------------------------

class SentinelLoginView(LoginView):
    template_name = "surveillance/login.html"
    authentication_form = LoginForm
    redirect_authenticated_user = True

    def form_valid(self, form):
        response = super().form_valid(form)
        log_action(self.request, "LOGIN", target="Sistem", detail="Pengguna masuk ke sistem.")
        return response

    def form_invalid(self, form):
        messages.error(self.request, "Nama pengguna atau kata sandi tidak sesuai.")
        return super().form_invalid(form)


class SentinelLogoutView(LoginRequiredMixin, View):
    def post(self, request):
        log_action(request, "LOGOUT", target="Sistem", detail="Pengguna keluar dari sistem.")
        from django.contrib.auth import logout

        logout(request)
        messages.info(request, "Anda telah keluar dari sistem.")
        return redirect("surveillance:login")


# ---------------------------------------------------------------------------
# Dashboard
# ---------------------------------------------------------------------------

class DashboardView(LoginRequiredMixin, TemplateView):
    template_name = "surveillance/ops_center.html"

    def get_context_data(self, **kwargs):
        ctx = super().get_context_data(**kwargs)
        cameras = list(Camera.objects.all().order_by("device_type", "name"))
        payload = [camera_payload(c) for c in cameras]
        active = sum(1 for c in cameras if c.status in (Camera.Status.ONLINE, Camera.Status.PATROL))
        offline = sum(1 for c in cameras if c.status == Camera.Status.OFFLINE)
        standby = sum(1 for c in cameras if c.status == Camera.Status.STANDBY)
        maintenance = sum(1 for c in cameras if c.status == Camera.Status.MAINTENANCE)
        pending = Event.objects.filter(acknowledged=False).select_related("camera")[:12]
        recent_events = list(Event.objects.select_related("camera")[:12])
        batteries = [c.battery_percent for c in cameras if c.battery_percent is not None]
        avg_battery = round(sum(batteries) / len(batteries)) if batteries else 72
        zone_counts = {}
        for c in cameras:
            z = c.zone or "Unassigned"
            zone_counts.setdefault(z, 0)
            zone_counts[z] += 1
        ctx.update(
            {
                "cameras_payload": payload,
                "total_cameras": len(cameras),
                "active_count": active,
                "offline_count": offline,
                "standby_count": standby,
                "maintenance_count": maintenance,
                "pending_events_count_total": Event.objects.filter(acknowledged=False).count(),
                "recent_events": recent_events,
                "recent_events_payload": [
                    {
                        "id": e.pk,
                        "message": e.message,
                        "severity": e.severity,
                        "severity_label": e.get_severity_display(),
                        "type": e.event_type,
                        "type_label": e.get_event_type_display(),
                        "occurred_at": timezone.localtime(e.occurred_at).strftime("%H:%M:%S"),
                        "occurred_at_full": timezone.localtime(e.occurred_at).strftime("%d-%m-%Y %H:%M:%S"),
                        "camera": e.camera.name if e.camera else "System",
                        "camera_id": e.camera_id,
                        "acknowledged": e.acknowledged,
                    }
                    for e in recent_events
                ],
                "pending_events": list(pending),
                "avg_battery": avg_battery,
                "zone_counts": zone_counts,
                "cctv_count": sum(1 for c in cameras if c.device_type == Camera.DeviceType.CCTV),
                "bodycam_count": sum(1 for c in cameras if c.device_type == Camera.DeviceType.BODYCAM),
                "drone_count": sum(1 for c in cameras if c.device_type == Camera.DeviceType.DRONE),
                "alarm_count": sum(1 for c in cameras if c.device_type == Camera.DeviceType.ALARM),
                "ops_state_url": reverse("surveillance:api_ops_state"),
            }
        )
        return ctx


# ---------------------------------------------------------------------------
# Live monitor
# ---------------------------------------------------------------------------

class LiveMonitorView(LoginRequiredMixin, TemplateView):
    template_name = "surveillance/live.html"

    def get_context_data(self, **kwargs):
        ctx = super().get_context_data(**kwargs)
        cameras = list(Camera.objects.filter(is_active=True))
        ctx["cameras"] = cameras
        ctx["cameras_payload"] = [camera_payload(c) for c in cameras]
        ctx["camera_total"] = Camera.objects.count()
        ctx["status_api_url"] = reverse("surveillance:api_camera_status")
        return ctx


class CameraDetailView(LoginRequiredMixin, TemplateView):
    template_name = "surveillance/camera_detail.html"

    def get_context_data(self, **kwargs):
        ctx = super().get_context_data(**kwargs)
        cam = get_object_or_404(Camera, pk=kwargs["pk"])
        ctx["camera"] = cam
        ctx["camera_payload"] = camera_payload(cam)
        ctx["recordings"] = list(cam.recordings.all()[:8])
        ctx["events"] = list(cam.events.select_related("camera", "acknowledged_by")[:6])
        return ctx


@login_required
def camera_snapshot(request, pk):
    """Proxy snapshot: mengambil frame dari server agar tidak terkena CORS/mixed-content."""
    cam = get_object_or_404(Camera, pk=pk)
    data = capture_snapshot_frame(cam)
    if not data:
        mark_camera_seen(cam, online=False)
        resp = HttpResponse(status=503)
        resp["Cache-Control"] = "no-store"
        return resp
    mark_camera_seen(cam, online=True)
    resp = HttpResponse(data, content_type="image/jpeg")
    resp["Cache-Control"] = "no-store, max-age=0"
    return resp


@login_required
@require_POST
def camera_heartbeat(request, pk):
    cam = get_object_or_404(Camera, pk=pk)
    online = True
    try:
        if request.body:
            payload = json.loads(request.body.decode("utf-8"))
            online = bool(payload.get("online", True))
    except (ValueError, UnicodeDecodeError):
        pass
    mark_camera_seen(cam, online=online)
    return JsonResponse({"ok": True, "status": cam.status, "status_label": cam.get_status_display()})


@login_required
def api_camera_status(request):
    cameras = Camera.objects.all()
    data = [
        {
            "id": c.pk,
            "status": c.status,
            "status_label": c.get_status_display(),
            "last_seen": timezone.localtime(c.last_seen).strftime("%d/%m/%Y %H:%M:%S") if c.last_seen else None,
        }
        for c in cameras
    ]
    return JsonResponse({"cameras": data, "pending_events": Event.objects.filter(acknowledged=False).count()})


@login_required
def api_ops_state(request):
    cameras = list(Camera.objects.all().order_by("device_type", "name"))
    events = list(Event.objects.select_related("camera").order_by("-occurred_at")[:20])
    batteries = [c.battery_percent for c in cameras if c.battery_percent is not None]
    avg_battery = round(sum(batteries) / len(batteries)) if batteries else 72
    active = sum(1 for c in cameras if c.status in (Camera.Status.ONLINE, Camera.Status.PATROL))
    offline = sum(1 for c in cameras if c.status == Camera.Status.OFFLINE)
    return JsonResponse(
        {
            "now": timezone.localtime().strftime("%d-%m-%Y %H:%M:%S"),
            "summary": {
                "active": active,
                "offline": offline,
                "total_alerts": Event.objects.count(),
                "pending_alerts": Event.objects.filter(acknowledged=False).count(),
                "avg_battery": avg_battery,
                "total": len(cameras),
            },
            "cameras": [camera_payload(c) for c in cameras],
            "events": [
                {
                    "id": e.pk,
                    "message": e.message,
                    "severity": e.severity,
                    "severity_label": e.get_severity_display(),
                    "type": e.event_type,
                    "type_label": e.get_event_type_display(),
                    "occurred_at": timezone.localtime(e.occurred_at).strftime("%H:%M:%S"),
                    "occurred_at_full": timezone.localtime(e.occurred_at).strftime("%d-%m-%Y %H:%M:%S"),
                    "camera": e.camera.name if e.camera else "System",
                    "camera_id": e.camera_id,
                    "acknowledged": e.acknowledged,
                }
                for e in events
            ],
        }
    )


# ---------------------------------------------------------------------------
# Stream demo sintetis
# ---------------------------------------------------------------------------

@login_required
def demo_snapshot(request, code):
    resp = HttpResponse(demo.snapshot_bytes(code), content_type="image/jpeg")
    resp["Cache-Control"] = "no-store"
    return resp


@login_required
def demo_mjpeg(request, code):
    try:
        height = min(max(int(request.GET.get("h", 540)), 180), 1080)
    except ValueError:
        height = 540
    width = int(height * 16 / 9)
    resp = StreamingHttpResponse(
        demo.mjpeg_stream(code, width=width, height=height),
        content_type="multipart/x-mixed-replace; boundary=frame",
    )
    resp["Cache-Control"] = "no-store"
    return resp


# ---------------------------------------------------------------------------
# Kamera (CRUD)
# ---------------------------------------------------------------------------

class CameraListView(LoginRequiredMixin, ListView):
    model = Camera
    template_name = "surveillance/cameras.html"
    context_object_name = "cameras"
    paginate_by = 24

    def get_queryset(self):
        qs = Camera.objects.all()
        q = (self.request.GET.get("q") or "").strip()
        status = self.request.GET.get("status") or ""
        if q:
            qs = qs.filter(Q(name__icontains=q) | Q(code__icontains=q) | Q(location__icontains=q))
        if status in dict(Camera.Status.choices):
            qs = qs.filter(status=status)
        return qs

    def get_context_data(self, **kwargs):
        ctx = super().get_context_data(**kwargs)
        ctx["q"] = self.request.GET.get("q", "")
        ctx["status_filter"] = self.request.GET.get("status", "")
        ctx["status_choices"] = Camera.Status.choices
        ctx["total_cameras"] = Camera.objects.count()
        return ctx


class CameraCreateView(OperatorRequiredMixin, CreateView):
    model = Camera
    form_class = CameraForm
    template_name = "surveillance/camera_form.html"
    extra_context = {"form_title": "Tambah Kamera", "submit_label": "Simpan Kamera"}

    def form_valid(self, form):
        response = super().form_valid(form)
        log_action(self.request, "CAMERA_CREATE", target=str(self.object), detail=f"Kamera baru dibuat: {self.object.stream_url}")
        messages.success(self.request, f"Kamera {self.object.name} berhasil ditambahkan.")
        return response


class CameraUpdateView(OperatorRequiredMixin, UpdateView):
    model = Camera
    form_class = CameraForm
    template_name = "surveillance/camera_form.html"

    def get_context_data(self, **kwargs):
        ctx = super().get_context_data(**kwargs)
        ctx["form_title"] = f"Ubah Kamera — {self.object.code}"
        ctx["submit_label"] = "Simpan Perubahan"
        ctx["camera"] = self.object
        return ctx

    def form_valid(self, form):
        response = super().form_valid(form)
        log_action(self.request, "CAMERA_UPDATE", target=str(self.object), detail="Pengaturan kamera diubah.")
        messages.success(self.request, f"Kamera {self.object.name} berhasil diperbarui.")
        return response


class CameraDeleteView(AdminRequiredMixin, DeleteView):
    model = Camera
    template_name = "surveillance/confirm_delete.html"
    success_url = reverse_lazy("surveillance:cameras")

    def get_context_data(self, **kwargs):
        ctx = super().get_context_data(**kwargs)
        ctx.update(
            {
                "title": "Hapus Kamera",
                "message": f"Kamera {self.object.name} ({self.object.code}) beserta rekaman dan event terkait akan dihapus permanen.",
                "cancel_url": self.object.get_absolute_url(),
            }
        )
        return ctx

    def form_valid(self, form):
        name = str(self.object)
        response = super().form_valid(form)
        log_action(self.request, "CAMERA_DELETE", target=name, detail="Kamera dihapus permanen.")
        messages.success(self.request, f"Kamera {name} telah dihapus.")
        return response


# ---------------------------------------------------------------------------
# Integrasi perangkat
# ---------------------------------------------------------------------------

class IntegrationListView(LoginRequiredMixin, ListView):
    model = IntegrationDevice
    template_name = "surveillance/integrations.html"
    context_object_name = "devices"
    paginate_by = 20

    def get_queryset(self):
        qs = IntegrationDevice.objects.annotate(camera_count=Count("cameras")).order_by("name")
        q = (self.request.GET.get("q") or "").strip()
        if q:
            qs = qs.filter(Q(name__icontains=q) | Q(host__icontains=q) | Q(location__icontains=q))
        return qs

    def get_context_data(self, **kwargs):
        ctx = super().get_context_data(**kwargs)
        ctx["q"] = self.request.GET.get("q", "")
        ctx["total_devices"] = IntegrationDevice.objects.count()
        ctx["total_linked_cameras"] = Camera.objects.filter(integration__isnull=False).count()
        return ctx


class IntegrationCreateView(OperatorRequiredMixin, CreateView):
    model = IntegrationDevice
    form_class = IntegrationDeviceForm
    template_name = "surveillance/integration_form.html"
    success_url = reverse_lazy("surveillance:integrations")
    extra_context = {"form_title": "Tambah Perangkat", "submit_label": "Simpan & Tambah Kamera"}

    def form_valid(self, form):
        form.instance.created_by = self.request.user
        response = super().form_valid(form)
        created = 0
        if form.cleaned_data.get("create_channels"):
            created = self.object.provision_cameras()
        log_action(
            self.request,
            "INTEGRATION_CREATE",
            target=str(self.object),
            detail=f"Perangkat integrasi dibuat ({self.object.get_vendor_display()}), {created} kamera ditambahkan.",
        )
        messages.success(self.request, f"Perangkat {self.object.name} berhasil ditambahkan. {created} kamera dibuat.")
        return response


class IntegrationUpdateView(OperatorRequiredMixin, UpdateView):
    model = IntegrationDevice
    form_class = IntegrationDeviceForm
    template_name = "surveillance/integration_form.html"
    success_url = reverse_lazy("surveillance:integrations")

    def get_context_data(self, **kwargs):
        ctx = super().get_context_data(**kwargs)
        ctx["form_title"] = f"Ubah Perangkat — {self.object.name}"
        ctx["submit_label"] = "Simpan Perubahan"
        ctx["device"] = self.object
        return ctx

    def form_valid(self, form):
        response = super().form_valid(form)
        created = 0
        if form.cleaned_data.get("create_channels"):
            created = self.object.provision_cameras()
        log_action(self.request, "INTEGRATION_UPDATE", target=str(self.object), detail=f"Perangkat integrasi diubah, {created} kamera baru dibuat.")
        messages.success(self.request, f"Perangkat {self.object.name} berhasil diperbarui. {created} kamera baru dibuat.")
        return response


class IntegrationDeleteView(AdminRequiredMixin, DeleteView):
    model = IntegrationDevice
    template_name = "surveillance/confirm_delete.html"
    success_url = reverse_lazy("surveillance:integrations")

    def get_context_data(self, **kwargs):
        ctx = super().get_context_data(**kwargs)
        ctx.update(
            {
                "title": "Hapus Perangkat Integrasi",
                "message": f"Perangkat {self.object.name} ({self.object.host}) akan dihapus. Kamera yang sudah dibuat tetap tersimpan.",
                "cancel_url": reverse("surveillance:integrations"),
            }
        )
        return ctx

    def form_valid(self, form):
        name = self.object.name
        response = super().form_valid(form)
        log_action(self.request, "INTEGRATION_DELETE", target=name, detail="Perangkat integrasi dihapus.")
        messages.success(self.request, f"Perangkat {name} telah dihapus.")
        return response


@login_required
@require_POST
def integration_sync(request, pk):
    if not request.user.can_operate:
        raise PermissionDenied("Hanya operator atau administrator yang dapat menyinkronkan perangkat.")
    device = get_object_or_404(IntegrationDevice, pk=pk)
    created = device.provision_cameras()
    log_action(request, "INTEGRATION_SYNC", target=str(device), detail=f"Sinkronisasi channel, {created} kamera baru.")
    if created:
        messages.success(request, f"{created} kamera baru dibuat untuk perangkat {device.name}.")
    else:
        messages.info(request, f"Semua channel {device.name} sudah memiliki kamera.")
    return redirect("surveillance:integrations")


@login_required
@require_POST
def integration_test(request, pk):
    if not request.user.can_operate:
        raise PermissionDenied("Hanya operator atau administrator yang dapat menguji perangkat.")
    device = get_object_or_404(IntegrationDevice, pk=pk)
    ok, message = device.test_connection()
    log_action(request, "INTEGRATION_TEST", target=str(device), detail=f"Uji koneksi: {message}")
    if ok:
        messages.success(request, message)
    else:
        messages.error(request, message)
    return redirect("surveillance:integrations")


# ---------------------------------------------------------------------------
# Playback & rekaman
# ---------------------------------------------------------------------------

class PlaybackView(LoginRequiredMixin, TemplateView):
    template_name = "surveillance/playback.html"

    def get_context_data(self, **kwargs):
        ctx = super().get_context_data(**kwargs)
        today = timezone.localdate()
        selected_date = parse_date(self.request.GET.get("date"), today)
        camera_id = (self.request.GET.get("camera") or "").strip()
        selected_camera = None
        cameras = list(Camera.objects.all())
        if camera_id.isdigit():
            selected_camera = next((c for c in cameras if str(c.pk) == camera_id), None)

        qs = Recording.objects.filter(started_at__date=selected_date).select_related("camera")
        if selected_camera:
            qs = qs.filter(camera=selected_camera)
        recordings = list(qs.order_by("started_at"))

        tz = timezone.get_current_timezone()
        day_start = timezone.make_aware(datetime.combine(selected_date, datetime.min.time()), tz)
        items = []
        for rec in recordings:
            local_start = timezone.localtime(rec.started_at)
            start_sec = max(0.0, (local_start - day_start).total_seconds())
            duration = float(rec.duration_seconds or 0)
            end_sec = min(86400.0, start_sec + duration) if duration > 0 else start_sec + 5
            items.append(
                {
                    "id": rec.pk,
                    "title": rec.display_title,
                    "camera": rec.camera.name,
                    "camera_code": rec.camera.code,
                    "camera_id": rec.camera_id,
                    "start_sec": round(start_sec, 2),
                    "end_sec": round(end_sec, 2),
                    "duration": rec.duration_seconds or 0,
                    "duration_display": rec.duration_display,
                    "size_display": rec.size_display,
                    "source": rec.get_source_display(),
                    "start_label": local_start.strftime("%H:%M:%S"),
                    "date_label": local_start.strftime("%d/%m/%Y"),
                    "url": reverse("surveillance:recording_file", args=[rec.pk]),
                    "download_url": reverse("surveillance:recording_file", args=[rec.pk]) + "?download=1",
                    "detail_url": reverse("surveillance:camera_detail", args=[rec.camera_id]),
                }
            )

        ctx.update(
            {
                "cameras": cameras,
                "selected_camera": selected_camera,
                "selected_camera_id": str(selected_camera.pk) if selected_camera else "",
                "selected_date": selected_date,
                "is_today": selected_date == today,
                "prev_date": (selected_date - timedelta(days=1)).isoformat(),
                "next_date": (selected_date + timedelta(days=1)).isoformat(),
                "today_iso": today.isoformat(),
                "yesterday_iso": (today - timedelta(days=1)).isoformat(),
                "recordings": recordings,
                "playback_items": items,
                "total_recordings": len(items),
                "total_duration_seconds": sum(i["duration"] for i in items),
                "timeline_hours": list(range(0, 25, 2)),
            }
        )
        return ctx


class RecordingListView(LoginRequiredMixin, ListView):
    model = Recording
    template_name = "surveillance/recordings.html"
    context_object_name = "recordings"
    paginate_by = 12

    def get_filters(self):
        camera_id = (self.request.GET.get("camera") or "").strip()
        date_from = parse_date(self.request.GET.get("date_from"))
        date_to = parse_date(self.request.GET.get("date_to"))
        q = (self.request.GET.get("q") or "").strip()
        return camera_id, date_from, date_to, q

    def get_queryset(self):
        camera_id, date_from, date_to, q = self.get_filters()
        qs = Recording.objects.select_related("camera", "uploaded_by")
        if camera_id.isdigit():
            qs = qs.filter(camera_id=int(camera_id))
        if date_from:
            qs = qs.filter(started_at__date__gte=date_from)
        if date_to:
            qs = qs.filter(started_at__date__lte=date_to)
        if q:
            qs = qs.filter(Q(title__icontains=q) | Q(camera__name__icontains=q) | Q(camera__code__icontains=q))
        return qs

    def get_context_data(self, **kwargs):
        ctx = super().get_context_data(**kwargs)
        camera_id, date_from, date_to, q = self.get_filters()
        ctx.update(
            {
                "cameras": Camera.objects.all(),
                "camera_filter": camera_id,
                "date_from": date_from.isoformat() if date_from else "",
                "date_to": date_to.isoformat() if date_to else "",
                "q": q,
                "total_found": ctx["paginator"].count if ctx.get("paginator") else 0,
            }
        )
        return ctx


class RecordingUploadView(OperatorRequiredMixin, CreateView):
    model = Recording
    form_class = RecordingUploadForm
    template_name = "surveillance/recording_form.html"
    extra_context = {"form_title": "Unggah Rekaman", "submit_label": "Unggah & Simpan"}

    def get_initial(self):
        initial = super().get_initial()
        initial["started_at"] = timezone.localtime().replace(second=0, microsecond=0)
        return initial

    def form_valid(self, form):
        rec = form.instance
        rec.source = Recording.Source.UPLOAD
        rec.uploaded_by = self.request.user
        response = super().form_valid(form)
        updated = False
        if not self.object.duration_seconds:
            try:
                duration = probe_video_duration(self.object.file.path)
            except (OSError, ValueError):
                duration = 0
            if duration:
                self.object.duration_seconds = duration
                updated = True
        if not self.object.size_bytes:
            try:
                self.object.size_bytes = self.object.file.size
                updated = True
            except (OSError, ValueError):
                pass
        if updated:
            self.object.save(update_fields=["duration_seconds", "size_bytes"])
        log_action(
            self.request,
            "RECORDING_UPLOAD",
            target=str(self.object),
            detail=f"Rekaman diunggah: {self.object.display_title} ({self.object.duration_display})",
        )
        messages.success(self.request, f"Rekaman '{self.object.display_title}' berhasil diunggah.")
        local_day = timezone.localtime(self.object.started_at).date().isoformat()
        return redirect(reverse("surveillance:playback") + f"?camera={self.object.camera_id}&date={local_day}")


class RecordingDeleteView(OperatorRequiredMixin, DeleteView):
    model = Recording
    template_name = "surveillance/confirm_delete.html"
    success_url = reverse_lazy("surveillance:recordings")

    def get_context_data(self, **kwargs):
        ctx = super().get_context_data(**kwargs)
        ctx.update(
            {
                "title": "Hapus Rekaman",
                "message": f"Rekaman '{self.object.display_title}' ({self.object.camera.name}) akan dihapus permanen dari penyimpanan.",
                "cancel_url": reverse("surveillance:recordings"),
            }
        )
        return ctx

    def form_valid(self, form):
        label = f"{self.object.camera.code} - {self.object.display_title}"
        response = super().form_valid(form)
        log_action(self.request, "RECORDING_DELETE", target=label, detail="Rekaman dihapus permanen.")
        messages.success(self.request, f"Rekaman '{label}' telah dihapus.")
        return response


class _RangeFileIterator:
    def __init__(self, file_obj, remaining):
        self.file_obj = file_obj
        self.remaining = remaining

    def __iter__(self):
        return self

    def __next__(self):
        if self.remaining <= 0:
            self.close()
            raise StopIteration
        chunk = self.file_obj.read(min(64 * 1024, self.remaining))
        if not chunk:
            self.close()
            raise StopIteration
        self.remaining -= len(chunk)
        return chunk

    def close(self):
        try:
            self.file_obj.close()
        except Exception:  # noqa: BLE001
            pass


@login_required
def recording_file(request, pk):
    """Sajikan berkas rekaman dengan dukungan HTTP Range agar seek/playback lancar."""
    rec = get_object_or_404(Recording.objects.select_related("camera"), pk=pk)
    if not rec.file:
        raise Http404("Berkas rekaman tidak tersedia.")
    try:
        path = rec.file.path
    except NotImplementedError:
        raise Http404("Penyimpanan rekaman tidak mendukung akses berkas langsung.")
    if not os.path.isfile(path):
        raise Http404("Berkas rekaman tidak ditemukan di penyimpanan.")

    size = os.path.getsize(path)
    content_type = mimetypes.guess_type(path)[0] or "application/octet-stream"
    is_download = request.GET.get("download") == "1"
    filename = os.path.basename(path)

    base_headers = {"Accept-Ranges": "bytes"}
    if is_download:
        base_headers["Content-Disposition"] = f'attachment; filename="{filename}"'
        log_action(request, "RECORDING_DOWNLOAD", target=str(rec), detail=f"Unduh rekaman: {filename}")

    range_header = (request.headers.get("Range") or "").strip()
    if range_header:
        m = re.match(r"bytes=(\d*)-(\d*)$", range_header)
        if m and (m.group(1) or m.group(2)):
            if m.group(1) == "":
                suffix = int(m.group(2))
                start = max(size - suffix, 0)
                end = size - 1
            else:
                start = int(m.group(1))
                end = int(m.group(2)) if m.group(2) else size - 1
            end = min(end, size - 1)
            if start > end or start >= size:
                resp = HttpResponse(status=416)
                resp["Content-Range"] = f"bytes */{size}"
                return resp
            length = end - start + 1
            f = open(path, "rb")
            f.seek(start)
            resp = StreamingHttpResponse(_RangeFileIterator(f, length), status=206, content_type=content_type)
            resp["Content-Length"] = str(length)
            resp["Content-Range"] = f"bytes {start}-{end}/{size}"
            for k, v in base_headers.items():
                resp[k] = v
            return resp

    resp = FileResponse(open(path, "rb"), content_type=content_type)
    resp["Content-Length"] = str(size)
    for k, v in base_headers.items():
        resp[k] = v
    return resp


# ---------------------------------------------------------------------------
# Event & insiden
# ---------------------------------------------------------------------------

def _event_filters(request):
    camera_id = (request.GET.get("camera") or "").strip()
    etype = request.GET.get("type") or ""
    severity = request.GET.get("severity") or ""
    status = request.GET.get("status") or ""
    q = (request.GET.get("q") or "").strip()
    date_from = parse_date(request.GET.get("date_from"))
    date_to = parse_date(request.GET.get("date_to"))
    return camera_id, etype, severity, status, q, date_from, date_to


def _filter_events(request):
    camera_id, etype, severity, status, q, date_from, date_to = _event_filters(request)
    qs = Event.objects.select_related("camera", "acknowledged_by")
    if camera_id.isdigit():
        qs = qs.filter(camera_id=int(camera_id))
    if etype in dict(Event.Type.choices):
        qs = qs.filter(event_type=etype)
    if severity in dict(Event.Severity.choices):
        qs = qs.filter(severity=severity)
    if status == "open":
        qs = qs.filter(acknowledged=False)
    elif status == "ack":
        qs = qs.filter(acknowledged=True)
    if q:
        qs = qs.filter(Q(message__icontains=q) | Q(camera__name__icontains=q) | Q(camera__code__icontains=q))
    if date_from:
        qs = qs.filter(occurred_at__date__gte=date_from)
    if date_to:
        qs = qs.filter(occurred_at__date__lte=date_to)
    return qs


class EventListView(LoginRequiredMixin, ListView):
    model = Event
    template_name = "surveillance/events.html"
    context_object_name = "events"
    paginate_by = 15

    def get_queryset(self):
        return _filter_events(self.request)

    def get_context_data(self, **kwargs):
        ctx = super().get_context_data(**kwargs)
        camera_id, etype, severity, status, q, date_from, date_to = _event_filters(self.request)
        ctx.update(
            {
                "cameras": Camera.objects.all(),
                "type_choices": Event.Type.choices,
                "severity_choices": Event.Severity.choices,
                "camera_filter": camera_id,
                "type_filter": etype,
                "severity_filter": severity,
                "status_filter": status,
                "q": q,
                "date_from": date_from.isoformat() if date_from else "",
                "date_to": date_to.isoformat() if date_to else "",
                "open_count": Event.objects.filter(acknowledged=False).count(),
                "total_found": ctx["paginator"].count if ctx.get("paginator") else 0,
                "querystring": self.request.GET.urlencode(),
            }
        )
        return ctx


class EventCreateView(OperatorRequiredMixin, CreateView):
    model = Event
    form_class = EventForm
    template_name = "surveillance/event_form.html"
    extra_context = {"form_title": "Laporkan Event / Insiden", "submit_label": "Simpan Laporan"}

    def get_initial(self):
        initial = super().get_initial()
        initial["occurred_at"] = timezone.localtime().replace(second=0, microsecond=0)
        initial["event_type"] = Event.Type.MANUAL
        camera_id = self.request.GET.get("camera")
        if camera_id and camera_id.isdigit():
            initial["camera"] = camera_id
        return initial

    def form_valid(self, form):
        form.instance.created_by = self.request.user
        response = super().form_valid(form)
        log_action(
            self.request,
            "EVENT_CREATE",
            target=str(self.object),
            detail=f"Event dilaporkan: [{self.object.get_severity_display()}] {self.object.message[:300]}",
        )
        messages.success(self.request, "Event berhasil dicatat.")
        return response


@login_required
@require_POST
def event_ack(request, pk):
    if not request.user.can_operate:
        raise PermissionDenied("Hanya operator atau administrator yang dapat menindaklanjuti event.")
    event = get_object_or_404(Event, pk=pk)
    if event.acknowledged:
        messages.info(request, "Event tersebut sudah ditindaklanjuti.")
    else:
        event.acknowledge(request.user)
        log_action(request, "EVENT_ACK", target=str(event), detail=f"Event ditindaklanjuti oleh {request.user.get_username()}.")
        messages.success(request, "Event ditandai sudah ditindaklanjuti.")
    return redirect(safe_next(request, reverse("surveillance:events")))


@login_required
@require_POST
def event_ack_all(request):
    if not request.user.can_operate:
        raise PermissionDenied("Hanya operator atau administrator yang dapat menindaklanjuti event.")
    now = timezone.now()
    count = Event.objects.filter(acknowledged=False).update(acknowledged=True, acknowledged_by=request.user, acknowledged_at=now)
    if count:
        log_action(request, "EVENT_ACK_ALL", target="Semua event terbuka", detail=f"{count} event ditindaklanjuti sekaligus.")
        messages.success(request, f"{count} event ditandai sudah ditindaklanjuti.")
    else:
        messages.info(request, "Tidak ada event terbuka.")
    return redirect(safe_next(request, reverse("surveillance:events")))


@login_required
def event_snapshot(request, pk):
    event = get_object_or_404(Event, pk=pk)
    if not event.snapshot:
        raise Http404("Event ini tidak memiliki tangkapan layar.")
    try:
        path = event.snapshot.path
    except NotImplementedError:
        raise Http404
    if not os.path.isfile(path):
        raise Http404("Berkas tangkapan layar tidak ditemukan.")
    return FileResponse(open(path, "rb"), content_type=mimetypes.guess_type(path)[0] or "image/jpeg")


@login_required
def event_export_csv(request):
    qs = _filter_events(request).order_by("-occurred_at")
    response = HttpResponse(content_type="text/csv; charset=utf-8")
    stamp = timezone.localtime().strftime("%Y%m%d_%H%M%S")
    response["Content-Disposition"] = f'attachment; filename="sentinel_events_{stamp}.csv"'
    response.write("\ufeff")
    writer = csv.writer(response)
    writer.writerow(["Waktu Kejadian", "Kamera", "Kode", "Jenis", "Tingkat", "Status", "Pesan", "Ditindaklanjuti Oleh", "Waktu Tindak Lanjut"])
    for e in qs:
        writer.writerow(
            [
                timezone.localtime(e.occurred_at).strftime("%Y-%m-%d %H:%M:%S"),
                e.camera.name if e.camera else "-",
                e.camera.code if e.camera else "-",
                e.get_event_type_display(),
                e.get_severity_display(),
                "Selesai" if e.acknowledged else "Terbuka",
                e.message,
                e.acknowledged_by.get_username() if e.acknowledged_by else "",
                timezone.localtime(e.acknowledged_at).strftime("%Y-%m-%d %H:%M:%S") if e.acknowledged_at else "",
            ]
        )
    log_action(request, "EVENT_EXPORT", target="Data event", detail=f"Ekspor CSV {qs.count()} event.")
    return response


# ---------------------------------------------------------------------------
# Pengguna & audit (admin)
# ---------------------------------------------------------------------------

class UserListView(AdminRequiredMixin, ListView):
    model = User
    template_name = "surveillance/users.html"
    context_object_name = "users"
    paginate_by = 20

    def get_queryset(self):
        qs = User.objects.all().order_by("username")
        q = (self.request.GET.get("q") or "").strip()
        role = self.request.GET.get("role") or ""
        if q:
            qs = qs.filter(Q(username__icontains=q) | Q(first_name__icontains=q) | Q(last_name__icontains=q) | Q(email__icontains=q))
        if role in dict(User.Role.choices):
            qs = qs.filter(role=role)
        return qs

    def get_context_data(self, **kwargs):
        ctx = super().get_context_data(**kwargs)
        ctx["q"] = self.request.GET.get("q", "")
        ctx["role_filter"] = self.request.GET.get("role", "")
        ctx["role_choices"] = User.Role.choices
        return ctx


class UserCreateView(AdminRequiredMixin, CreateView):
    model = User
    form_class = UserCreateForm
    template_name = "surveillance/user_form.html"
    success_url = reverse_lazy("surveillance:users")
    extra_context = {"form_title": "Tambah Pengguna", "submit_label": "Buat Pengguna", "is_create": True}

    def form_valid(self, form):
        response = super().form_valid(form)
        log_action(self.request, "USER_CREATE", target=self.object.get_username(), detail=f"Pengguna baru dibuat dengan peran {self.object.get_role_display()}.")
        messages.success(self.request, f"Pengguna {self.object.username} berhasil dibuat.")
        return response


class UserUpdateView(AdminRequiredMixin, UpdateView):
    model = User
    form_class = UserUpdateForm
    template_name = "surveillance/user_form.html"
    success_url = reverse_lazy("surveillance:users")

    def get_context_data(self, **kwargs):
        ctx = super().get_context_data(**kwargs)
        ctx["form_title"] = f"Ubah Pengguna — {self.object.username}"
        ctx["submit_label"] = "Simpan Perubahan"
        ctx["is_create"] = False
        return ctx

    def form_valid(self, form):
        if self.object.pk == self.request.user.pk:
            self.object.is_active = True
            self.object.role = User.Role.ADMIN
        response = super().form_valid(form)
        log_action(self.request, "USER_UPDATE", target=self.object.get_username(), detail=f"Data pengguna diperbarui (peran: {self.object.get_role_display()}).")
        messages.success(self.request, f"Pengguna {self.object.username} berhasil diperbarui.")
        return response


class UserDeleteView(AdminRequiredMixin, DeleteView):
    model = User
    template_name = "surveillance/confirm_delete.html"
    success_url = reverse_lazy("surveillance:users")

    def get_context_data(self, **kwargs):
        ctx = super().get_context_data(**kwargs)
        ctx.update(
            {
                "title": "Hapus Pengguna",
                "message": f"Pengguna {self.object.username} akan dihapus permanen. Riwayat audit tetap tersimpan.",
                "cancel_url": reverse("surveillance:users"),
            }
        )
        return ctx

    def form_valid(self, form):
        if self.object.pk == self.request.user.pk:
            messages.error(self.request, "Anda tidak dapat menghapus akun sendiri.")
            return redirect("surveillance:users")
        username = self.object.username
        response = super().form_valid(form)
        log_action(self.request, "USER_DELETE", target=username, detail="Pengguna dihapus permanen.")
        messages.success(self.request, f"Pengguna {username} telah dihapus.")
        return response


class AuditLogListView(AdminRequiredMixin, ListView):
    model = AuditLog
    template_name = "surveillance/audit.html"
    context_object_name = "logs"
    paginate_by = 25

    def get_queryset(self):
        qs = AuditLog.objects.select_related("user")
        q = (self.request.GET.get("q") or "").strip()
        action = (self.request.GET.get("action") or "").strip()
        if q:
            qs = qs.filter(Q(username__icontains=q) | Q(target__icontains=q) | Q(detail__icontains=q))
        if action:
            qs = qs.filter(action=action)
        return qs

    def get_context_data(self, **kwargs):
        ctx = super().get_context_data(**kwargs)
        ctx["q"] = self.request.GET.get("q", "")
        ctx["action_filter"] = self.request.GET.get("action", "")
        ctx["actions"] = AuditLog.objects.values_list("action", flat=True).distinct().order_by("action")
        return ctx


# ---------------------------------------------------------------------------
# Profil
# ---------------------------------------------------------------------------

class ProfileView(LoginRequiredMixin, UpdateView):
    form_class = ProfileForm
    template_name = "surveillance/profile.html"
    success_url = reverse_lazy("surveillance:profile")

    def get_object(self, queryset=None):
        return self.request.user

    def get_context_data(self, **kwargs):
        ctx = super().get_context_data(**kwargs)
        ctx["recent_logs"] = AuditLog.objects.filter(user=self.request.user)[:8]
        ctx["is_admin"] = self.request.user.is_admin_role
        return ctx

    def form_valid(self, form):
        response = super().form_valid(form)
        log_action(self.request, "PROFILE_UPDATE", target=self.request.user.get_username(), detail="Profil diperbarui.")
        messages.success(self.request, "Profil berhasil diperbarui.")
        return response


class StyledPasswordChangeView(LoginRequiredMixin, PasswordChangeView):
    template_name = "surveillance/password_change.html"
    success_url = reverse_lazy("surveillance:profile")

    def get_form(self, form_class=None):
        form = super().get_form(form_class)
        for field in form.fields.values():
            field.widget.attrs["class"] = "form-input"
        return form

    def form_valid(self, form):
        response = super().form_valid(form)
        log_action(self.request, "PASSWORD_CHANGE", target=self.request.user.get_username(), detail="Kata sandi diubah.")
        messages.success(self.request, "Kata sandi berhasil diubah.")
        return response


class AnalyticsView(LoginRequiredMixin, TemplateView):
    template_name = "surveillance/analytics.html"

    def get_context_data(self, **kwargs):
        ctx = super().get_context_data(**kwargs)
        cameras = list(Camera.objects.all())
        events = Event.objects.all()
        ctx.update(
            {
                "total_cameras": len(cameras),
                "online_count": sum(1 for c in cameras if c.status == Camera.Status.ONLINE),
                "offline_count": sum(1 for c in cameras if c.status == Camera.Status.OFFLINE),
                "patrol_count": sum(1 for c in cameras if c.status == Camera.Status.PATROL),
                "standby_count": sum(1 for c in cameras if c.status == Camera.Status.STANDBY),
                "total_events": events.count(),
                "open_events": events.filter(acknowledged=False).count(),
                "critical_events": events.filter(severity=Event.Severity.CRITICAL).count(),
                "by_type": list(Camera.objects.values("device_type").annotate(total=Count("id")).order_by("device_type")),
                "by_zone": list(Camera.objects.exclude(zone="").values("zone").annotate(total=Count("id")).order_by("-total")),
                "recent_events": list(events.select_related("camera")[:10]),
                "cctv_count": sum(1 for c in cameras if c.device_type == Camera.DeviceType.CCTV),
                "bodycam_count": sum(1 for c in cameras if c.device_type == Camera.DeviceType.BODYCAM),
                "drone_count": sum(1 for c in cameras if c.device_type == Camera.DeviceType.DRONE),
                "alarm_count": sum(1 for c in cameras if c.device_type == Camera.DeviceType.ALARM),
            }
        )
        return ctx


class SettingsView(LoginRequiredMixin, TemplateView):
    template_name = "surveillance/settings.html"


# ---------------------------------------------------------------------------
# Halaman error
# ---------------------------------------------------------------------------

def error_403(request, exception=None):
    return render(request, "403.html", status=403)


def error_404(request, exception=None):
    return render(request, "404.html", status=404)
