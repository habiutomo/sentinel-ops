# SENTINEL — Security Operations Center (OPS CENTER)

Dashboard web pengawasan bergaya *tactical command center* dengan tema dark mode, peta interaktif, live feed, manajemen perangkat, playback, analitik, dan peringatan real-time. Dibangun dengan Django + Python.

## Fitur Utama

<img width="1366" height="726" alt="image" src="https://github.com/user-attachments/assets/10db36e4-9c7a-40c4-9655-3750b30a0c8e" />


- **OPS CENTER**: Peta interaktif (Leaflet, dark basemap & citra satelit) dengan marker perangkat berwarna sesuai tipe (CCTV, Bodycam, Drone, Alarm), pop-up detail, dan mode **Live Feed** (grid 2×2 / 3×3 / 4×4).
- **Device Directory**: Filter kategori (`ALL`, `CCTV`, `BODYCAM`, `DRONE`, `ALARM`), pencarian, status online/offline/standby/patrol, indikator baterai & sinyal; klik perangkat memfokuskan peta.
- **System Overview & Alerts**: Statistik aktif/offline/alert, gauge baterai rata-rata, breakdown zona (Perimeter, Interior, Mobile, Aerial), daftar alert real-time, dan banner `WARNING` / `CRITICAL ALERT`.
- **Manajemen**: Kamera, integrasi perangkat, rekaman & playback, event/insiden (ekspor CSV, tindak lanjut), pengguna & audit log, analytics, dan pengaturan.
- **Stream**: Mendukung MJPEG, snapshot, HLS, dan stream demo lokal simulasi CCTV tanpa kamera fisik.

## Tech Stack

- Backend: Python 3, Django 5
- Dependensi: `opencv-python`, `numpy`
- Frontend: HTML/CSS/JS dengan Leaflet & hls.js (vendor lokal di `surveillance/static/surveillance/vendor/`)
- Database: SQLite (`db.sqlite3`, tidak disimpan di repo)

## Instalasi (Windows)

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe manage.py migrate
.\.venv\Scripts\python.exe manage.py createsuperuser
.\.venv\Scripts\python.exe manage.py seed_sentinel
```

Jalankan server:

```powershell
.\.venv\Scripts\python.exe manage.py runserver 0.0.0.0:8000
```

Atau cukup klik dua kali `jalankan.bat` (migrasi otomatis lalu menjalankan server di port 8000).

Buka `http://127.0.0.1:8000/` untuk login, atau `http://IP-KOMPUTER:8000/` dari perangkat lain di jaringan lokal.

## Konfigurasi Lingkungan

| Variabel | Default | Keterangan |
| --- | --- | --- |
| `DJANGO_SECRET_KEY` | kunci dev | **Wajib diganti** di produksi |
| `DJANGO_DEBUG` | `1` | Set `0` di produksi |
| `DJANGO_ALLOWED_HOSTS` | `*` | Daftar host dipisah koma |
| `DJANGO_CSRF_TRUSTED_ORIGINS` | kosong | Asal CSRF tepercaya |
| `SENTINEL_MAX_UPLOAD_BYTES` | `4294967296` | Batas upload video (byte) |
| `SENTINEL_SNAPSHOT_CACHE_SECONDS` | `1.0` | Cache snapshot per kamera |
| `SENTINEL_CAPTURE_TIMEOUT_MS` | `4000` | Timeout OpenCV membuka stream |

## Struktur Proyek

- `sentinel/` — konfigurasi Django (settings, urls, wsgi, asgi)
- `surveillance/` — aplikasi utama (models, views, forms, services, urls, templates, static)
- `templates/` — template error global (404, 500)
- `manage.py`, `requirements.txt`, `jalankan.bat`, `task.txt`

## Catatan Keamanan

Kunci rahasia di `sentinel/settings.py` hanya untuk pengembangan. Sebelum dipublikasikan, atur `DJANGO_SECRET_KEY`, matikan `DJANGO_DEBUG`, batasi `DJANGO_ALLOWED_HOSTS`, dan gunakan HTTPS. File `.env`, database, media, dan file sementara tidak ikut ke repo (lihat `.gitignore`).
