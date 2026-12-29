from django.core.management.base import BaseCommand
from django.utils import timezone

from surveillance.models import Camera, Event


DEMO_DEVICES = [
    # CCTV - titik strategis wilayah Indonesia
    {"code": "JKT-GATE-A", "name": "Gerbang Utama - Jakarta", "location": "Jakarta Pusat, DKI Jakarta", "zone": "Perimeter", "device_type": "cctv", "status": "online", "latitude": -6.186486, "longitude": 106.834091, "signal_percent": 96},
    {"code": "SBY-PORT", "name": "Pelabuhan - Surabaya", "location": "Tanjung Perak, Surabaya", "zone": "Perimeter", "device_type": "cctv", "status": "online", "latitude": -7.198800, "longitude": 112.732600, "signal_percent": 92},
    {"code": "BDG-TERM", "name": "Terminal - Bandung", "location": "Terminal Leuwipanjang, Bandung", "zone": "Perimeter", "device_type": "cctv", "status": "online", "latitude": -6.945700, "longitude": 107.593300, "signal_percent": 89},
    {"code": "MDN-LOBBY", "name": "Lobby Komando - Medan", "location": "Medan Kota, Sumatera Utara", "zone": "Interior", "device_type": "cctv", "status": "online", "latitude": 3.595196, "longitude": 98.672226, "signal_percent": 98},
    {"code": "MKS-SRV", "name": "Ruang Server - Makassar", "location": "Makassar, Sulawesi Selatan", "zone": "Interior", "device_type": "cctv", "status": "maintenance", "latitude": -5.147665, "longitude": 119.432732, "signal_percent": 74},
    {"code": "DPS-WH", "name": "Gudang - Denpasar", "location": "Denpasar, Bali", "zone": "Interior", "device_type": "cctv", "status": "offline", "latitude": -8.670458, "longitude": 115.212631, "signal_percent": 0},
    # Bodycam - petugas lapangan
    {"code": "BC-JKT-01", "name": "Petugas Danu - Patroli Jakarta", "location": "Monas, Jakarta Pusat", "zone": "Mobile", "device_type": "bodycam", "status": "online", "latitude": -6.175392, "longitude": 106.827153, "battery_percent": 78, "signal_percent": 88},
    {"code": "BC-SBY-02", "name": "Petugas Cipta - Pos Surabaya", "location": "Wonokromo, Surabaya", "zone": "Mobile", "device_type": "bodycam", "status": "standby", "latitude": -7.291200, "longitude": 112.738800, "battery_percent": 64, "signal_percent": 84},
    {"code": "BC-MDN-03", "name": "Petugas Dani - Patroli Medan", "location": "Medan Baru, Sumatera Utara", "zone": "Mobile", "device_type": "bodycam", "status": "offline", "latitude": 3.585200, "longitude": 98.661400, "battery_percent": 12, "signal_percent": 0},
    {"code": "BC-BPN-04", "name": "Petugas Adi - Pos Balikpapan", "location": "Balikpapan, Kalimantan Timur", "zone": "Mobile", "device_type": "bodycam", "status": "patrol", "latitude": -1.237928, "longitude": 116.852852, "battery_percent": 71, "signal_percent": 91},
    # Drone
    {"code": "DRN-JKT", "name": "Drone Alpha - Patroli Jakarta", "location": "Sektor Udara Jakarta", "zone": "Aerial", "device_type": "drone", "status": "patrol", "latitude": -6.200000, "longitude": 106.845600, "battery_percent": 56, "signal_percent": 93},
    {"code": "DRN-JYP", "name": "Drone Bravo - Inspeksi Jayapura", "location": "Jayapura, Papua", "zone": "Aerial", "device_type": "drone", "status": "standby", "latitude": -2.591602, "longitude": 140.669006, "battery_percent": 88, "signal_percent": 95},
    # Alarm
    {"code": "ALM-JKT", "name": "Alarm - Ruang Teknis Jakarta", "location": "Jakarta Pusat, DKI Jakarta", "zone": "Interior", "device_type": "alarm", "status": "online", "latitude": -6.190000, "longitude": 106.830000, "signal_percent": 100},
]


class Command(BaseCommand):
    help = "Seed demo devices and alerts for SENTINEL OPS CENTER"

    def handle(self, *args, **options):
        created = 0
        updated = 0
        demo_codes = {item["code"] for item in DEMO_DEVICES}
        old_demo_codes = [
            "GATE-A", "GATE-B", "PARK-E", "LOBBY-01", "SRV-01", "WH-BAY2",
            "BC-DANU", "BC-CIPTA", "BC-DANI", "BC-ADI", "DRN-ALPHA", "DRN-NORTH", "ALM-TECH",
        ]
        Camera.objects.filter(code__in=[c for c in old_demo_codes if c not in demo_codes]).delete()

        for item in DEMO_DEVICES:
            code = item["code"]
            defaults = {
                "name": item["name"],
                "location": item["location"],
                "zone": item["zone"],
                "device_type": item["device_type"],
                "status": item["status"],
                "is_active": True,
                "stream_type": Camera.StreamType.MJPEG if item["device_type"] != "alarm" else Camera.StreamType.SNAPSHOT,
                "stream_url": f"/demo/{code.lower()}/mjpeg/" if item["device_type"] != "alarm" else f"/demo/{code.lower()}/snapshot/",
                "latitude": item.get("latitude"),
                "longitude": item.get("longitude"),
                "battery_percent": item.get("battery_percent"),
                "signal_percent": item.get("signal_percent"),
                "snapshot_interval": 4,
                "description": f"Perangkat demo {item['device_type'].upper()} untuk OPS CENTER wilayah Indonesia.",
            }
            obj, was_created = Camera.objects.update_or_create(code=code, defaults=defaults)
            if item["status"] == "online":
                Camera.objects.filter(pk=obj.pk).update(last_seen=timezone.now())
            created += int(was_created)
            updated += int(not was_created)

        now = timezone.now()
        if not Event.objects.exists():
            jkt = Camera.objects.filter(code="JKT-GATE-A").first()
            drone = Camera.objects.filter(code="DRN-JKT").first()
            wh = Camera.objects.filter(code="DPS-WH").first()
            srv = Camera.objects.filter(code="MKS-SRV").first()
            dani = Camera.objects.filter(code="BC-MDN-03").first()
            samples = [
                (jkt, "motion", "medium", "Gerakan terdeteksi - Gerbang Utama Jakarta", 2),
                (drone, "other", "low", "Drone Alpha kembali ke pangkalan - Jakarta", 5),
                (wh, "intrusion", "critical", "Intrusi terdeteksi - Gudang Denpasar", 8),
                (srv, "other", "high", "Penyimpanan server 85% - Makassar", 14),
                (dani, "offline", "high", "Sinyal hilang - Petugas Dani (Medan)", 20),
            ]
            for cam, etype, sev, msg, mins in samples:
                Event.objects.create(
                    camera=cam,
                    event_type=etype,
                    severity=sev,
                    message=msg,
                    occurred_at=now - timezone.timedelta(minutes=mins),
                )
        self.stdout.write(self.style.SUCCESS(f"Seed complete. created={created} updated={updated} devices={Camera.objects.count()} events={Event.objects.count()}"))
