from django.urls import path

from . import views

app_name = "surveillance"

urlpatterns = [
    # Autentikasi
    path("masuk/", views.SentinelLoginView.as_view(), name="login"),
    path("keluar/", views.SentinelLogoutView.as_view(), name="logout"),
    # Dashboard & live
    path("", views.DashboardView.as_view(), name="dashboard"),
    path("live/", views.LiveMonitorView.as_view(), name="live"),
    # Kamera
    path("kamera/", views.CameraListView.as_view(), name="cameras"),
    path("kamera/tambah/", views.CameraCreateView.as_view(), name="camera_create"),
    path("kamera/<int:pk>/", views.CameraDetailView.as_view(), name="camera_detail"),
    path("kamera/<int:pk>/ubah/", views.CameraUpdateView.as_view(), name="camera_update"),
    path("kamera/<int:pk>/hapus/", views.CameraDeleteView.as_view(), name="camera_delete"),
    path("kamera/<int:pk>/snapshot/", views.camera_snapshot, name="camera_snapshot"),
    path("kamera/<int:pk>/heartbeat/", views.camera_heartbeat, name="camera_heartbeat"),
    # Integrasi perangkat
    path("integrasi/", views.IntegrationListView.as_view(), name="integrations"),
    path("integrasi/tambah/", views.IntegrationCreateView.as_view(), name="integration_create"),
    path("integrasi/<int:pk>/ubah/", views.IntegrationUpdateView.as_view(), name="integration_update"),
    path("integrasi/<int:pk>/hapus/", views.IntegrationDeleteView.as_view(), name="integration_delete"),
    path("integrasi/<int:pk>/sinkron/", views.integration_sync, name="integration_sync"),
    path("integrasi/<int:pk>/uji/", views.integration_test, name="integration_test"),
    # Stream demo lokal
    path("demo/<str:code>/snapshot/", views.demo_snapshot, name="demo_snapshot"),
    path("demo/<str:code>/mjpeg/", views.demo_mjpeg, name="demo_mjpeg"),
    # Playback & rekaman
    path("playback/", views.PlaybackView.as_view(), name="playback"),
    path("rekaman/", views.RecordingListView.as_view(), name="recordings"),
    path("rekaman/unggah/", views.RecordingUploadView.as_view(), name="recording_upload"),
    path("rekaman/<int:pk>/hapus/", views.RecordingDeleteView.as_view(), name="recording_delete"),
    path("rekaman/<int:pk>/file/", views.recording_file, name="recording_file"),
    # Event & insiden
    path("event/", views.EventListView.as_view(), name="events"),
    path("event/lapor/", views.EventCreateView.as_view(), name="event_create"),
    path("event/ekspor/", views.event_export_csv, name="event_export"),
    path("event/tindak-lanjut-semua/", views.event_ack_all, name="event_ack_all"),
    path("event/<int:pk>/tindak-lanjut/", views.event_ack, name="event_ack"),
    path("event/<int:pk>/snapshot/", views.event_snapshot, name="event_snapshot"),
    # API
    path("api/kamera/status/", views.api_camera_status, name="api_camera_status"),
    path("api/ops/state/", views.api_ops_state, name="api_ops_state"),
    # Analytics / Settings
    path("analytics/", views.AnalyticsView.as_view(), name="analytics"),
    path("settings/", views.SettingsView.as_view(), name="settings"),
    # Pengguna & audit
    path("pengguna/", views.UserListView.as_view(), name="users"),
    path("pengguna/tambah/", views.UserCreateView.as_view(), name="user_create"),
    path("pengguna/<int:pk>/ubah/", views.UserUpdateView.as_view(), name="user_update"),
    path("pengguna/<int:pk>/hapus/", views.UserDeleteView.as_view(), name="user_delete"),
    path("audit/", views.AuditLogListView.as_view(), name="audit"),
    # Profil
    path("profil/", views.ProfileView.as_view(), name="profile"),
    path("profil/sandi/", views.StyledPasswordChangeView.as_view(), name="password_change"),
]
