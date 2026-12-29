"""Layanan bersama: audit log, status kamera, dan pengambilan snapshot."""
import logging
import os
import re
import urllib.request

from django.conf import settings
from django.core.cache import cache
from django.utils import timezone

from . import demo
from .models import AuditLog, Camera, Event

logger = logging.getLogger(__name__)

DEMO_URL_RE = re.compile(r"^/demo/(?P<code>[A-Za-z0-9_-]+)/(?P<mode>snapshot|mjpeg)/?$")
ALLOWED_SCHEMES = ("http://", "https://", "rtsp://", "rtsps://", "rtmp://", "rtmps://", "udp://", "tcp://")


def get_client_ip(request):
    forwarded = request.META.get("HTTP_X_FORWARDED_FOR")
    if forwarded:
        return forwarded.split(",")[0].strip()
    return request.META.get("REMOTE_ADDR")


def log_action(request, action, target="", detail=""):
    """Catat aktivitas pengguna ke AuditLog."""
    user = getattr(request, "user", None)
    if user is None or not user.is_authenticated:
        return
    AuditLog.objects.create(
        user=user,
        username=user.get_username(),
        action=action,
        target=str(target)[:200],
        detail=str(detail)[:2000],
        ip_address=get_client_ip(request),
    )


def demo_code_from_url(url):
    m = DEMO_URL_RE.match(url or "")
    return m.group("code") if m else None


def mark_camera_seen(camera, online=True):
    """Perbarui status & last_seen kamera. Event offline/online dibuat bila berubah."""
    now = timezone.now()
    if online:
        desired = Camera.Status.ONLINE
    else:
        # Jangan langsung menandai offline karena satu kegagalan sesaat.
        grace = 30
        if camera.last_seen and (now - camera.last_seen).total_seconds() < grace:
            return
        if camera.last_seen is None and camera.status != Camera.Status.ONLINE:
            return
        desired = Camera.Status.OFFLINE

    old = camera.status
    changed = old != desired
    stale = camera.last_seen is None or (now - camera.last_seen).total_seconds() > 20
    if not changed and not stale:
        return

    fields = {"last_seen": now}
    if changed:
        fields["status"] = desired
    Camera.objects.filter(pk=camera.pk).update(**fields)
    camera.last_seen = now
    camera.status = desired

    if changed and not getattr(camera, "_skip_status_event", False):
        if desired == Camera.Status.OFFLINE:
            Event.objects.create(
                camera=camera,
                event_type=Event.Type.OFFLINE,
                severity=Event.Severity.HIGH,
                message=f"Kamera {camera.name} ({camera.code}) tidak mengirim sinyal.",
            )
        elif desired == Camera.Status.ONLINE and old == Camera.Status.OFFLINE:
            Event.objects.create(
                camera=camera,
                event_type=Event.Type.ONLINE,
                severity=Event.Severity.LOW,
                message=f"Kamera {camera.name} ({camera.code}) kembali online.",
            )


def _jpeg_encode(frame, quality=82):
    import cv2

    ok, buf = cv2.imencode(".jpg", frame, [int(cv2.IMWRITE_JPEG_QUALITY), quality])
    return buf.tobytes() if ok else None


def _cv2_grab(url):
    """Ambil satu frame dari stream memakai OpenCV/FFmpeg dengan batas waktu."""
    try:
        import cv2
    except ImportError:  # pragma: no cover
        logger.warning("OpenCV tidak terpasang; snapshot stream tidak tersedia.")
        return None
    os.environ.setdefault("OPENCV_FFMPEG_CAPTURE_OPTIONS", "rtsp_transport;tcp")
    timeout = settings.SENTINEL_CAPTURE_TIMEOUT_MS
    try:
        params = [cv2.CAP_PROP_OPEN_TIMEOUT_MSEC, timeout, cv2.CAP_PROP_READ_TIMEOUT_MSEC, timeout]
        cap = cv2.VideoCapture(url, cv2.CAP_FFMPEG, params)
    except Exception:  # noqa: BLE001
        cap = None
        try:
            cap = cv2.VideoCapture(url)
        except Exception:  # noqa: BLE001
            return None
    if cap is None or not cap.isOpened():
        if cap is not None:
            cap.release()
        return None
    try:
        ok, frame = cap.read()
        if not ok or frame is None:
            return None
        return _jpeg_encode(frame)
    except Exception:  # noqa: BLE001
        logger.exception("Gagal membaca frame dari %s", url)
        return None
    finally:
        cap.release()


def capture_snapshot_frame(camera, use_cache=True):
    """Ambil satu frame JPEG dari kamera. Mengembalikan bytes atau None."""
    cache_key = f"sentinel:snapshot:{camera.pk}"
    if use_cache:
        cached = cache.get(cache_key)
        if cached:
            return cached

    data = None
    url = camera.stream_url or ""

    if camera.is_demo and demo_code_from_url(url):
        try:
            data = demo.snapshot_bytes(demo_code_from_url(url))
        except Exception:  # noqa: BLE001
            logger.exception("Gagal membuat frame demo untuk %s", camera.code)
    elif camera.stream_type == Camera.StreamType.SNAPSHOT and url.lower().startswith(("http://", "https://")):
        try:
            req = urllib.request.Request(url, headers={"User-Agent": "SentinelSurveillance/1.0"})
            with urllib.request.urlopen(req, timeout=settings.SENTINEL_CAPTURE_TIMEOUT_MS / 1000 + 2) as resp:
                content_type = resp.headers.get("Content-Type", "")
                raw = resp.read(5 * 1024 * 1024)
            if content_type.startswith("image/") and raw:
                data = raw
        except Exception:  # noqa: BLE001
            data = None
    elif camera.stream_type != Camera.StreamType.SNAPSHOT:
        data = _cv2_grab(url)

    if data:
        cache.set(cache_key, data, timeout=settings.SENTINEL_SNAPSHOT_CACHE_SECONDS)
    return data
