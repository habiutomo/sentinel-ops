"""Sumber stream demo sintetis (dipakai untuk uji coba tanpa kamera fisik).

Menghasilkan frame bergambar gerak sederhana memakai OpenCV, sehingga
fitur live monitor, snapshot, dan event gerakan dapat dicoba secara lokal.
"""
import math
import time
from datetime import datetime

import cv2
import numpy as np

_font = cv2.FONT_HERSHEY_SIMPLEX


def _scaled(value: float, base: int, size: int) -> int:
    return int(value * size / base)


def render_frame(code: str = "CAM-01", width: int = 960, height: int = 540, t: float | None = None) -> np.ndarray:
    """Buat satu frame BGR bergambar pemandangan malam dengan objek bergerak."""
    now = t if t is not None else time.time()
    frame = np.zeros((height, width, 3), dtype=np.uint8)

    # Latar: gradien langit malam
    top = np.array([38, 24, 16], dtype=np.float32)
    bottom = np.array([18, 14, 12], dtype=np.float32)
    gradient = np.linspace(0, 1, height, dtype=np.float32)[:, None, None]
    frame[:, :, :] = (top * (1 - gradient) + bottom * gradient).astype(np.uint8)

    # Garis perspektif lantai
    horizon = int(height * 0.45)
    for i in range(1, 14):
        y = horizon + int((height - horizon) * (i / 13) ** 1.4)
        cv2.line(frame, (0, y), (width, y), (40, 36, 32), 1)
    for i in range(-8, 9):
        x_bottom = int(width / 2 + i * width / 8)
        cv2.line(frame, (int(width / 2 + i * 14), horizon), (x_bottom, height), (40, 36, 32), 1)

    # Siluet bangunan
    buildings = [(0.02, 0.16, 0.24), (0.2, 0.1, 0.18), (0.34, 0.14, 0.3), (0.55, 0.09, 0.22), (0.68, 0.2, 0.26), (0.9, 0.1, 0.2)]
    for bx, bw, bh in buildings:
        x1 = int(bx * width)
        x2 = int((bx + bw) * width)
        y1 = horizon - int(bh * height)
        cv2.rectangle(frame, (x1, y1), (x2, horizon), (26, 30, 38), -1)
        for wy in range(y1 + 15, horizon - 15, 26):
            for wx in range(x1 + 12, x2 - 12, 24):
                lit = (wx * 7 + wy * 3 + int(now / 9)) % 5 == 0 or (wx + wy) % 7 == 0
                color = (70, 170, 210) if lit else (34, 38, 46)
                cv2.rectangle(frame, (wx, wy), (wx + 10, wy + 12), color, -1)

    # Pagar / gerbang
    gate_y = horizon + int(height * 0.06)
    cv2.line(frame, (0, gate_y), (width, gate_y), (70, 76, 86), 2)
    for gx in range(0, width, 26):
        cv2.line(frame, (gx, gate_y), (gx, gate_y + 26), (60, 66, 76), 2)

    # Objek bergerak: "orang" berjalan melintasi frame
    phase = (now % 14) / 14
    person_x = int(-60 + phase * (width + 120))
    person_h = int(height * 0.2)
    base_y = int(height * 0.86)
    bob = int(math.sin(now * 9) * 4)
    cx = person_x
    cv2.circle(frame, (cx, base_y - person_h + bob), int(person_h * 0.16), (60, 190, 240), -1)
    cv2.rectangle(
        frame,
        (cx - int(person_h * 0.13), base_y - int(person_h * 0.8) + bob),
        (cx + int(person_h * 0.13), base_y - int(person_h * 0.34)),
        (50, 150, 230),
        -1,
    )
    leg = int(math.sin(now * 9) * person_h * 0.12)
    cv2.line(frame, (cx - 6, base_y - int(person_h * 0.34)), (cx - 6 - leg, base_y), (40, 110, 190), 8)
    cv2.line(frame, (cx + 6, base_y - int(person_h * 0.34)), (cx + 6 + leg, base_y), (40, 110, 190), 8)

    # Objek kedua: "kendaraan" pada jalur lain
    vphase = (now % 23) / 23
    vx = int(width + 80 - vphase * (width + 200))
    vy = int(height * 0.62)
    cv2.rectangle(frame, (vx, vy - 34), (vx + 110, vy), (90, 110, 140), -1)
    cv2.rectangle(frame, (vx + 20, vy - 54), (vx + 80, vy - 34), (120, 140, 170), -1)
    cv2.circle(frame, (vx + 24, vy), 11, (20, 20, 20), -1)
    cv2.circle(frame, (vx + 88, vy), 11, (20, 20, 20), -1)

    # Efek garis pindai halus + noise kamera
    rng = np.random.default_rng(int(now * 3) % 100000)
    noise = rng.integers(0, 9, (height, width, 1), dtype=np.uint8)
    frame = cv2.add(frame, np.repeat(noise, 3, axis=2))
    scan_y = int((now * 90) % height)
    cv2.line(frame, (0, scan_y), (width, scan_y), (45, 45, 45), 2)

    # Overlay teks
    label = "".join(ch if ch.isalnum() or ch in "-_ " else "" for ch in code.upper())[:20] or "CAM"
    cv2.rectangle(frame, (0, 0), (width, 46), (10, 12, 16), -1)
    cv2.circle(frame, (24, 23), 7, (60, 60, 235), -1)
    cv2.putText(frame, "REC", (38, 30), _font, 0.55, (240, 240, 240), 1, cv2.LINE_AA)
    cv2.putText(frame, f"DEMO FEED - {label}", (_scaled(120, 960, width), 30), _font, 0.55 * width / 960 + 0.1, (200, 210, 220), 1, cv2.LINE_AA)
    stamp = datetime.now().strftime("%d/%m/%Y  %H:%M:%S")
    cv2.putText(frame, stamp, (width - int(300 * width / 960), 30), _font, 0.55 * width / 960 + 0.1, (160, 230, 170), 1, cv2.LINE_AA)
    cv2.putText(frame, "SENTINEL SURVEILLANCE", (16, height - 16), _font, 0.5, (150, 160, 170), 1, cv2.LINE_AA)
    return frame


def encode_jpeg(frame: np.ndarray, quality: int = 82) -> bytes:
    ok, buf = cv2.imencode(".jpg", frame, [int(cv2.IMWRITE_JPEG_QUALITY), quality])
    if not ok:
        raise RuntimeError("Gagal meng-encode frame JPEG")
    return buf.tobytes()


def snapshot_bytes(code: str = "CAM-01") -> bytes:
    return encode_jpeg(render_frame(code))


def mjpeg_stream(code: str = "CAM-01", fps: float = 8.0, width: int = 960, height: int = 540):
    """Generator multipart/x-mixed-replace untuk stream MJPEG demo."""
    delay = 1.0 / max(fps, 1.0)
    while True:
        jpg = encode_jpeg(render_frame(code, width=width, height=height), quality=78)
        yield b"--frame\r\nContent-Type: image/jpeg\r\nContent-Length: " + str(len(jpg)).encode() + b"\r\n\r\n" + jpg + b"\r\n"
        time.sleep(delay)
