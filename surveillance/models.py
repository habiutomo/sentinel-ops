import os

from django.contrib.auth.models import AbstractUser
from django.core.exceptions import ValidationError
from django.db import models
from django.db.models.signals import post_delete
from django.dispatch import receiver
from django.urls import reverse
from django.utils import timezone


class User(AbstractUser):
    """Pengguna aplikasi dengan peran akses."""

    class Role(models.TextChoices):
        ADMIN = "admin", "Administrator"
        OPERATOR = "operator", "Operator"
        VIEWER = "viewer", "Pengamat"

    role = models.CharField("Peran", max_length=16, choices=Role.choices, default=Role.VIEWER)
    phone = models.CharField("Telepon", max_length=30, blank=True)
    jabatan = models.CharField("Jabatan / Unit", max_length=120, blank=True)

    def save(self, *args, **kwargs):
        if self.is_superuser:
            self.role = self.Role.ADMIN
        super().save(*args, **kwargs)

    @property
    def is_admin_role(self):
        return self.is_superuser or self.role == self.Role.ADMIN

    @property
    def can_operate(self):
        return self.is_superuser or self.role in (self.Role.ADMIN, self.Role.OPERATOR)

    @property
    def role_label(self):
        return self.get_role_display()


def recording_upload_path(instance, filename):
    ext = os.path.splitext(filename)[1].lower() or ".mp4"
    started = timezone.localtime(instance.started_at or timezone.now())
    return f"recordings/{instance.camera.code}/{started.strftime('%Y%m%d_%H%M%S')}{ext}"


def event_snapshot_path(instance, filename):
    ext = os.path.splitext(filename)[1].lower() or ".jpg"
    stamp = timezone.localtime(instance.occurred_at or timezone.now()).strftime("%Y%m%d_%H%M%S")
    code = instance.camera.code if instance.camera_id else "UMUM"
    return f"events/{code}_{stamp}{ext}"


class Camera(models.Model):
    class StreamType(models.TextChoices):
        HLS = "hls", "HLS (.m3u8)"
        MJPEG = "mjpeg", "MJPEG"
        SNAPSHOT = "snapshot", "Snapshot JPEG"
        MP4 = "mp4", "Video HTTP (mp4/webm)"
        RTSP = "rtsp", "RTSP (relay/snapshot)"

    class Status(models.TextChoices):
        ONLINE = "online", "Online"
        OFFLINE = "offline", "Offline"
        MAINTENANCE = "maintenance", "Pemeliharaan"
        STANDBY = "standby", "Standby"
        PATROL = "patrol", "Patrol"

    class DeviceType(models.TextChoices):
        CCTV = "cctv", "CCTV"
        BODYCAM = "bodycam", "Bodycam"
        DRONE = "drone", "Drone"
        ALARM = "alarm", "Alarm"

    name = models.CharField("Nama kamera", max_length=120)
    code = models.CharField("Kode", max_length=32, unique=True, help_text="Contoh: CAM-01, GATE-A")
    location = models.CharField("Lokasi", max_length=160)
    description = models.TextField("Keterangan", blank=True)
    stream_url = models.CharField(
        "URL stream",
        max_length=500,
        help_text="URL HLS/MJPEG/JPEG/RTSP, atau path internal yang diawali '/'.",
    )
    stream_type = models.CharField("Tipe stream", max_length=16, choices=StreamType.choices, default=StreamType.HLS)
    status = models.CharField("Status", max_length=16, choices=Status.choices, default=Status.OFFLINE)
    device_type = models.CharField("Tipe perangkat", max_length=16, choices=DeviceType.choices, default=DeviceType.CCTV)
    zone = models.CharField("Zona", max_length=60, blank=True)
    latitude = models.FloatField("Latitude", null=True, blank=True)
    longitude = models.FloatField("Longitude", null=True, blank=True)
    battery_percent = models.PositiveSmallIntegerField("Baterai (%)", null=True, blank=True)
    signal_percent = models.PositiveSmallIntegerField("Sinyal (%)", null=True, blank=True)
    is_active = models.BooleanField("Aktif dipantau", default=True)
    snapshot_interval = models.PositiveSmallIntegerField("Interval snapshot (detik)", default=5)
    integration = models.ForeignKey(
        "surveillance.IntegrationDevice", on_delete=models.SET_NULL, null=True, blank=True, related_name="cameras", verbose_name="Perangkat integrasi"
    )
    last_seen = models.DateTimeField("Terakhir terlihat", null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["name"]
        verbose_name = "Kamera"
        verbose_name_plural = "Kamera"

    def __str__(self):
        return f"{self.code} - {self.name}"

    def get_absolute_url(self):
        return reverse("surveillance:camera_detail", args=[self.pk])

    @property
    def is_demo(self):
        return self.stream_url.startswith("/demo/")

    @property
    def needs_relay(self):
        return self.stream_type == self.StreamType.RTSP

    def save(self, *args, **kwargs):
        old_status = None
        if self.pk:
            old_status = Camera.objects.filter(pk=self.pk).values_list("status", flat=True).first()
        self.code = (self.code or "").strip().upper()
        if self.snapshot_interval and self.snapshot_interval < 2:
            self.snapshot_interval = 2
        super().save(*args, **kwargs)
        if old_status and old_status != self.status and not getattr(self, "_skip_status_event", False):
            if self.status == self.Status.OFFLINE:
                Event.objects.create(
                    camera=self,
                    event_type=Event.Type.OFFLINE,
                    severity=Event.Severity.HIGH,
                    message=f"Kamera {self.name} ({self.code}) terdeteksi offline.",
                )
            elif self.status == self.Status.ONLINE and old_status == self.Status.OFFLINE:
                Event.objects.create(
                    camera=self,
                    event_type=Event.Type.ONLINE,
                    severity=Event.Severity.LOW,
                    message=f"Kamera {self.name} ({self.code}) kembali online.",
                )


class IntegrationDevice(models.Model):
    """Perangkat sumber video (NVR/DVR/kamera IP) yang diintegrasikan ke sistem."""

    class Vendor(models.TextChoices):
        HIKVISION = "hikvision", "Hikvision"
        DAHUA = "dahua", "Dahua"
        ONVIF = "onvif", "ONVIF / Kamera IP"
        GENERIC_RTSP = "generic_rtsp", "RTSP generik"
        GENERIC_HLS = "generic_hls", "HLS generik"

    name = models.CharField("Nama perangkat", max_length=120)
    vendor = models.CharField("Merek / protokol", max_length=20, choices=Vendor.choices, default=Vendor.GENERIC_RTSP)
    host = models.CharField("Alamat IP / host", max_length=160, help_text="Contoh: 192.168.1.64 atau nvr.local")
    port = models.PositiveIntegerField("Port", default=554)
    username = models.CharField("Nama pengguna", max_length=80, blank=True)
    password = models.CharField("Kata sandi", max_length=120, blank=True)
    channel_count = models.PositiveSmallIntegerField("Jumlah channel", default=1)
    stream_type = models.CharField("Tipe stream", max_length=16, choices=Camera.StreamType.choices, default=Camera.StreamType.RTSP)
    location = models.CharField("Lokasi default", max_length=160, blank=True)
    description = models.TextField("Keterangan", blank=True)
    last_test_at = models.DateTimeField("Terakhir diuji", null=True, blank=True)
    last_test_ok = models.BooleanField("Uji terakhir berhasil", null=True, blank=True)
    last_test_message = models.CharField("Hasil uji terakhir", max_length=255, blank=True)
    created_by = models.ForeignKey(
        "surveillance.User", on_delete=models.SET_NULL, null=True, blank=True, related_name="integrations_created"
    )
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["name"]
        verbose_name = "Perangkat Integrasi"
        verbose_name_plural = "Perangkat Integrasi"

    def __str__(self):
        return f"{self.name} ({self.host})"

    @property
    def code_prefix(self):
        base = "".join(ch if ch.isalnum() else "-" for ch in (self.name or "DEV").upper())
        base = "-".join(part for part in base.split("-") if part)[:20]
        return base or "DEV"

    def channel_url(self, channel):
        from urllib.parse import quote

        user = quote(self.username or "", safe="")
        pwd = quote(self.password or "", safe="")
        auth = f"{user}:{pwd}@" if user else ""
        host = self.host.strip()
        port = self.port
        if self.vendor == self.Vendor.HIKVISION:
            return f"rtsp://{auth}{host}:{port}/Streaming/Channels/{channel}01"
        if self.vendor == self.Vendor.DAHUA:
            return f"rtsp://{auth}{host}:{port}/cam/realmonitor?channel={channel}&subtype=0"
        if self.vendor == self.Vendor.GENERIC_HLS or self.stream_type == Camera.StreamType.HLS:
            scheme = "https" if self.stream_type == Camera.StreamType.HLS and port == 443 else "http"
            suffix = f":{port}" if port not in (80, 443) else ""
            return f"{scheme}://{host}{suffix}/live/ch{channel}/index.m3u8"
        return f"rtsp://{auth}{host}:{port}/stream{channel}"

    def provision_cameras(self):
        """Buat kamera untuk channel yang belum terdaftar. Mengembalikan jumlah kamera baru."""
        created = 0
        stype = Camera.StreamType.HLS if self.vendor == self.Vendor.GENERIC_HLS else Camera.StreamType.RTSP
        for ch in range(1, self.channel_count + 1):
            code = f"{self.code_prefix}-CH{ch:02d}"
            if Camera.objects.filter(code=code).exists():
                continue
            Camera.objects.create(
                name=f"{self.name} CH{ch:02d}",
                code=code,
                location=self.location or self.host,
                description=f"Dibuat otomatis dari integrasi {self.name} ({self.get_vendor_display()}).",
                stream_url=self.channel_url(ch),
                stream_type=stype,
                integration=self,
            )
            created += 1
        return created

    def test_connection(self):
        """Cek apakah host dan port perangkat bisa dihubungi."""
        import socket

        from django.utils import timezone as tz

        ok = False
        try:
            with socket.create_connection((self.host.strip(), int(self.port)), timeout=3):
                ok = True
            message = f"Terhubung ke {self.host}:{self.port}."
        except OSError as exc:
            message = f"Gagal terhubung ke {self.host}:{self.port} ({exc.__class__.__name__})."
        self.last_test_at = tz.now()
        self.last_test_ok = ok
        self.last_test_message = message
        self.save(update_fields=["last_test_at", "last_test_ok", "last_test_message"])
        return ok, message


class Recording(models.Model):
    class Source(models.TextChoices):
        AUTO = "auto", "Rekaman Otomatis"
        UPLOAD = "upload", "Unggah Manual"

    camera = models.ForeignKey(Camera, on_delete=models.CASCADE, related_name="recordings", verbose_name="Kamera")
    title = models.CharField("Judul", max_length=200, blank=True)
    file = models.FileField("Berkas", upload_to=recording_upload_path)
    started_at = models.DateTimeField("Mulai", db_index=True)
    ended_at = models.DateTimeField("Selesai", null=True, blank=True)
    duration_seconds = models.PositiveIntegerField("Durasi (detik)", default=0)
    size_bytes = models.BigIntegerField("Ukuran (byte)", default=0)
    source = models.CharField("Sumber", max_length=10, choices=Source.choices, default=Source.UPLOAD)
    uploaded_by = models.ForeignKey(
        "surveillance.User", on_delete=models.SET_NULL, null=True, blank=True, related_name="recordings_uploaded"
    )
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-started_at"]
        indexes = [models.Index(fields=["camera", "started_at"])]
        verbose_name = "Rekaman"
        verbose_name_plural = "Rekaman"

    def __str__(self):
        return f"{self.camera.code} • {self.display_title}"

    def clean(self):
        if self.ended_at and self.started_at and self.ended_at < self.started_at:
            raise ValidationError({"ended_at": "Waktu selesai tidak boleh lebih awal dari waktu mulai."})

    def save(self, *args, **kwargs):
        if self.started_at and self.ended_at and not self.duration_seconds:
            delta = (self.ended_at - self.started_at).total_seconds()
            self.duration_seconds = max(0, int(delta))
        try:
            if self.file and not self.size_bytes:
                self.size_bytes = self.file.size
        except (OSError, ValueError):
            pass
        super().save(*args, **kwargs)

    @property
    def display_title(self):
        if self.title:
            return self.title
        local = timezone.localtime(self.started_at)
        return f"Rekaman {local.strftime('%d/%m/%Y %H:%M')}"

    @property
    def duration_display(self):
        total = int(self.duration_seconds or 0)
        h, rem = divmod(total, 3600)
        m, s = divmod(rem, 60)
        return f"{h:02d}:{m:02d}:{s:02d}"

    @property
    def size_display(self):
        size = float(self.size_bytes or 0)
        for unit in ("B", "KB", "MB", "GB", "TB"):
            if size < 1024 or unit == "TB":
                return f"{size:.0f} {unit}" if unit == "B" else f"{size:.1f} {unit}"
            size /= 1024
        return f"{size:.1f} TB"

    @property
    def local_started_at(self):
        return timezone.localtime(self.started_at) if self.started_at else None


@receiver(post_delete, sender=Recording)
def delete_recording_file(sender, instance, **kwargs):
    if instance.file:
        instance.file.delete(save=False)


class Event(models.Model):
    class Type(models.TextChoices):
        MOTION = "motion", "Gerakan Terdeteksi"
        INTRUSION = "intrusion", "Intrusi"
        OFFLINE = "offline", "Kamera Offline"
        ONLINE = "online", "Kamera Online"
        TAMPER = "tamper", "Perusakan / Tamper"
        MANUAL = "manual", "Laporan Manual"
        OTHER = "other", "Lainnya"

    class Severity(models.TextChoices):
        LOW = "low", "Rendah"
        MEDIUM = "medium", "Sedang"
        HIGH = "high", "Tinggi"
        CRITICAL = "critical", "Kritis"

    camera = models.ForeignKey(
        Camera, on_delete=models.SET_NULL, null=True, blank=True, related_name="events", verbose_name="Kamera"
    )
    event_type = models.CharField("Jenis", max_length=16, choices=Type.choices, default=Type.MANUAL)
    severity = models.CharField("Tingkat", max_length=10, choices=Severity.choices, default=Severity.MEDIUM)
    message = models.TextField("Keterangan")
    occurred_at = models.DateTimeField("Waktu kejadian", default=timezone.now, db_index=True)
    snapshot = models.ImageField("Tangkapan layar", upload_to=event_snapshot_path, blank=True, null=True)
    acknowledged = models.BooleanField("Sudah ditindaklanjuti", default=False)
    acknowledged_by = models.ForeignKey(
        "surveillance.User", on_delete=models.SET_NULL, null=True, blank=True, related_name="events_acknowledged"
    )
    acknowledged_at = models.DateTimeField(null=True, blank=True)
    created_by = models.ForeignKey(
        "surveillance.User", on_delete=models.SET_NULL, null=True, blank=True, related_name="events_created"
    )
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-occurred_at"]
        verbose_name = "Event"
        verbose_name_plural = "Event & Insiden"

    def __str__(self):
        return f"[{self.get_severity_display()}] {self.get_event_type_display()} - {self.camera or 'Umum'}"

    def acknowledge(self, user):
        self.acknowledged = True
        self.acknowledged_by = user
        self.acknowledged_at = timezone.now()
        self.save(update_fields=["acknowledged", "acknowledged_by", "acknowledged_at"])

    @property
    def severity_css(self):
        return {
            self.Severity.LOW: "sev-low",
            self.Severity.MEDIUM: "sev-medium",
            self.Severity.HIGH: "sev-high",
            self.Severity.CRITICAL: "sev-critical",
        }.get(self.severity, "sev-medium")

    @property
    def type_css(self):
        return {
            self.Type.MOTION: "type-motion",
            self.Type.INTRUSION: "type-intrusion",
            self.Type.OFFLINE: "type-offline",
            self.Type.ONLINE: "type-online",
            self.Type.TAMPER: "type-tamper",
        }.get(self.event_type, "type-other")


class AuditLog(models.Model):
    user = models.ForeignKey(User, on_delete=models.SET_NULL, null=True, blank=True, related_name="audit_logs")
    username = models.CharField("Pengguna", max_length=150)
    action = models.CharField("Aksi", max_length=60, db_index=True)
    target = models.CharField("Objek", max_length=200, blank=True)
    detail = models.TextField("Detail", blank=True)
    ip_address = models.GenericIPAddressField("Alamat IP", null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True, db_index=True)

    class Meta:
        ordering = ["-created_at"]
        verbose_name = "Audit Log"
        verbose_name_plural = "Audit Log"

    def __str__(self):
        return f"{self.username} • {self.action} • {self.target}"
