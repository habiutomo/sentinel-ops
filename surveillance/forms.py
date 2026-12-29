import os
import re

from django import forms
from django.conf import settings
from django.contrib.auth.forms import AuthenticationForm, UserCreationForm
from django.contrib.auth.password_validation import validate_password
from django.core.exceptions import ValidationError

from .models import Camera, Event, IntegrationDevice, Recording, User
from .services import ALLOWED_SCHEMES

ALLOWED_VIDEO_EXT = (".mp4", ".webm", ".mkv", ".mov", ".m4v", ".avi", ".ts", ".ogv")

DT_LOCAL_FORMAT = "%Y-%m-%dT%H:%M"


def _style_fields(form):
    for name, field in form.fields.items():
        widget = field.widget
        css = "form-input"
        if isinstance(widget, (forms.CheckboxInput,)):
            css = "form-check"
        elif isinstance(widget, (forms.Select, forms.SelectMultiple)):
            css = "form-input form-select"
        elif isinstance(widget, forms.Textarea):
            css = "form-input form-textarea"
        elif isinstance(widget, forms.ClearableFileInput):
            css = "form-file"
        existing = widget.attrs.get("class", "")
        widget.attrs["class"] = f"{existing} {css}".strip()
        if isinstance(widget, forms.DateInput):
            widget.input_type = "date"
        if isinstance(widget, forms.DateTimeInput):
            widget.input_type = "datetime-local"
    return form


class LoginForm(AuthenticationForm):
    username = forms.CharField(label="Nama pengguna", widget=forms.TextInput(attrs={"autofocus": True, "autocomplete": "username", "placeholder": "Nama pengguna"}))
    password = forms.CharField(label="Kata sandi", widget=forms.PasswordInput(attrs={"autocomplete": "current-password", "placeholder": "Kata sandi"}))

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        for field in self.fields.values():
            field.widget.attrs["class"] = "form-input"
        self.error_messages["invalid_login"] = "Nama pengguna atau kata sandi tidak sesuai."


class CameraForm(forms.ModelForm):
    class Meta:
        model = Camera
        fields = [
            "name", "code", "device_type", "location", "zone", "description",
            "stream_url", "stream_type", "status", "is_active", "snapshot_interval",
            "latitude", "longitude", "battery_percent", "signal_percent",
        ]
        widgets = {
            "description": forms.Textarea(attrs={"rows": 3, "placeholder": "Keterangan tambahan tentang perangkat ini"}),
            "stream_url": forms.TextInput(attrs={"placeholder": "https://... / rtsp://... / /demo/CAM-01/snapshot/"}),
            "snapshot_interval": forms.NumberInput(attrs={"min": 2, "max": 300}),
            "battery_percent": forms.NumberInput(attrs={"min": 0, "max": 100}),
            "signal_percent": forms.NumberInput(attrs={"min": 0, "max": 100}),
            "latitude": forms.NumberInput(attrs={"step": "any", "placeholder": "-7.73"}),
            "longitude": forms.NumberInput(attrs={"step": "any", "placeholder": "109.00"}),
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        _style_fields(self)

    def clean_code(self):
        code = (self.cleaned_data.get("code") or "").strip().upper()
        if not re.match(r"^[A-Z0-9][A-Z0-9_-]{1,31}$", code):
            raise ValidationError("Kode 2-32 karakter: huruf, angka, tanda hubung, atau garis bawah.")
        return code

    def clean_snapshot_interval(self):
        value = self.cleaned_data.get("snapshot_interval") or 5
        if value < 2:
            raise ValidationError("Interval minimal 2 detik.")
        if value > 300:
            raise ValidationError("Interval maksimal 300 detik.")
        return value

    def clean_stream_url(self):
        url = (self.cleaned_data.get("stream_url") or "").strip()
        if url.startswith("/"):
            if url.startswith("//"):
                raise ValidationError("Gunakan path internal yang diawali satu garis miring, misalnya /demo/CAM-01/mjpeg/.")
            return url
        if not url.lower().startswith(ALLOWED_SCHEMES):
            raise ValidationError("URL harus diawali http://, https://, rtsp://, rtmp://, atau path internal '/'.")
        if " " in url:
            raise ValidationError("URL tidak boleh mengandung spasi.")
        return url


class IntegrationDeviceForm(forms.ModelForm):
    create_channels = forms.BooleanField(
        label="Buat kamera untuk setiap channel", required=False, initial=True, help_text="Kamera dibuat otomatis untuk channel yang belum ada."
    )

    class Meta:
        model = IntegrationDevice
        fields = [
            "name", "vendor", "host", "port", "username", "password",
            "channel_count", "stream_type", "location", "description",
        ]
        widgets = {
            "host": forms.TextInput(attrs={"placeholder": "192.168.1.64"}),
            "port": forms.NumberInput(attrs={"min": 1, "max": 65535}),
            "channel_count": forms.NumberInput(attrs={"min": 1, "max": 64}),
            "password": forms.PasswordInput(attrs={"autocomplete": "new-password"}),
            "description": forms.Textarea(attrs={"rows": 3, "placeholder": "Keterangan perangkat, misalnya NVR gedung A"}),
        }
        labels = {
            "host": "Alamat IP / host",
            "channel_count": "Jumlah channel",
            "location": "Lokasi default kamera",
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        _style_fields(self)
        self.fields["password"].required = False
        self.fields["password"].widget.render_value = True
        self.fields["create_channels"].widget.attrs["class"] = "form-check"

    def clean_host(self):
        host = (self.cleaned_data.get("host") or "").strip()
        if "://" in host or "/" in host or " " in host:
            raise ValidationError("Isi host saja tanpa http:// atau garis miring. Contoh: 192.168.1.64.")
        return host

    def clean_channel_count(self):
        value = self.cleaned_data.get("channel_count") or 1
        if value < 1 or value > 64:
            raise ValidationError("Jumlah channel harus 1 sampai 64.")
        return value

    def clean_port(self):
        value = self.cleaned_data.get("port") or 554
        if value < 1 or value > 65535:
            raise ValidationError("Port harus 1 sampai 65535.")
        return value


class RecordingUploadForm(forms.ModelForm):
    started_at = forms.DateTimeField(
        label="Waktu mulai", input_formats=[DT_LOCAL_FORMAT], widget=forms.DateTimeInput(format=DT_LOCAL_FORMAT, attrs={"type": "datetime-local"})
    )
    ended_at = forms.DateTimeField(
        label="Waktu selesai (opsional)",
        required=False,
        input_formats=[DT_LOCAL_FORMAT],
        widget=forms.DateTimeInput(format=DT_LOCAL_FORMAT, attrs={"type": "datetime-local"}),
    )

    class Meta:
        model = Recording
        fields = ["camera", "title", "file", "started_at", "ended_at"]
        widgets = {
            "title": forms.TextInput(attrs={"placeholder": "Contoh: Patroli malam area gerbang"}),
            "file": forms.ClearableFileInput(attrs={"accept": "video/*,.mkv,.ts,.m4v,.avi"}),
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        _style_fields(self)
        self.fields["camera"].queryset = Camera.objects.all()

    def clean_file(self):
        f = self.cleaned_data.get("file")
        if not f:
            raise ValidationError("Berkas rekaman wajib dipilih.")
        ext = os.path.splitext(f.name)[1].lower()
        if ext not in ALLOWED_VIDEO_EXT:
            raise ValidationError("Format berkas harus salah satu dari: " + ", ".join(ALLOWED_VIDEO_EXT))
        max_bytes = settings.SENTINEL_MAX_UPLOAD_BYTES
        if f.size and f.size > max_bytes:
            raise ValidationError(f"Ukuran berkas melebihi batas {max_bytes // (1024 * 1024)} MB.")
        return f

    def clean(self):
        cleaned = super().clean()
        started = cleaned.get("started_at")
        ended = cleaned.get("ended_at")
        if started and ended and ended < started:
            self.add_error("ended_at", "Waktu selesai tidak boleh lebih awal dari waktu mulai.")
        return cleaned


class EventForm(forms.ModelForm):
    occurred_at = forms.DateTimeField(
        label="Waktu kejadian",
        input_formats=[DT_LOCAL_FORMAT],
        widget=forms.DateTimeInput(format=DT_LOCAL_FORMAT, attrs={"type": "datetime-local"}),
    )

    class Meta:
        model = Event
        fields = ["camera", "event_type", "severity", "message", "occurred_at", "snapshot"]
        widgets = {
            "message": forms.Textarea(attrs={"rows": 4, "placeholder": "Jelaskan kejadian yang teramati..."}),
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        _style_fields(self)
        self.fields["camera"].queryset = Camera.objects.all()
        self.fields["snapshot"].required = False
        self.fields["snapshot"].widget.attrs["accept"] = "image/*"

    def clean_snapshot(self):
        img = self.cleaned_data.get("snapshot")
        if img and img.size > 8 * 1024 * 1024:
            raise ValidationError("Ukuran gambar maksimal 8 MB.")
        return img

    def clean_message(self):
        msg = (self.cleaned_data.get("message") or "").strip()
        if len(msg) < 5:
            raise ValidationError("Keterangan minimal 5 karakter.")
        return msg


class UserCreateForm(UserCreationForm):
    class Meta:
        model = User
        fields = ["username", "first_name", "last_name", "email", "role", "jabatan", "phone", "is_active"]

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        _style_fields(self)
        self.fields["email"].required = True
        self.fields["role"].initial = User.Role.VIEWER

    def clean_email(self):
        email = (self.cleaned_data.get("email") or "").strip().lower()
        if User.objects.filter(email__iexact=email).exists():
            raise ValidationError("Email sudah dipakai pengguna lain.")
        return email


class UserUpdateForm(forms.ModelForm):
    password1 = forms.CharField(label="Kata sandi baru", required=False, widget=forms.PasswordInput(attrs={"autocomplete": "new-password"}))
    password2 = forms.CharField(label="Ulangi kata sandi baru", required=False, widget=forms.PasswordInput(attrs={"autocomplete": "new-password"}))

    class Meta:
        model = User
        fields = ["username", "first_name", "last_name", "email", "role", "jabatan", "phone", "is_active"]

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        _style_fields(self)

    def clean_email(self):
        email = (self.cleaned_data.get("email") or "").strip().lower()
        if User.objects.filter(email__iexact=email).exclude(pk=self.instance.pk).exists():
            raise ValidationError("Email sudah dipakai pengguna lain.")
        return email

    def clean(self):
        cleaned = super().clean()
        p1, p2 = cleaned.get("password1"), cleaned.get("password2")
        if p1 or p2:
            if p1 != p2:
                self.add_error("password2", "Konfirmasi kata sandi tidak sama.")
            elif p1:
                try:
                    validate_password(p1, self.instance)
                except ValidationError as exc:
                    self.add_error("password1", exc)
        return cleaned

    def save(self, commit=True):
        user = super().save(commit=False)
        p1 = self.cleaned_data.get("password1")
        if p1:
            user.set_password(p1)
        if commit:
            user.save()
        return user


class ProfileForm(forms.ModelForm):
    class Meta:
        model = User
        fields = ["first_name", "last_name", "email", "jabatan", "phone"]
        labels = {"first_name": "Nama depan", "last_name": "Nama belakang"}

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        _style_fields(self)
