"""Anti-aliased geometric app icon generator (pure Python RGBA -> PNG / ICO)."""
from __future__ import annotations

import base64
import math
import struct
import zlib
from pathlib import Path


def _clamp(v: float, lo: float = 0.0, hi: float = 1.0) -> float:
    return lo if v < lo else hi if v > hi else v


def _smoothstep(edge0: float, edge1: float, x: float) -> float:
    t = _clamp((x - edge0) / (edge1 - edge0))
    return t * t * (3.0 - 2.0 * t)


def _sd_rounded_box(px: float, py: float, bx: float, by: float, r: float) -> float:
    qx = abs(px) - bx + r
    qy = abs(py) - by + r
    return math.hypot(max(qx, 0.0), max(qy, 0.0)) + min(max(qx, qy), 0.0) - r


def _sd_segment(px: float, py: float, ax: float, ay: float, bx: float, by: float) -> float:
    pax, pay = px - ax, py - ay
    bax, bay = bx - ax, by - ay
    denom = bax * bax + bay * bay
    h = _clamp((pax * bax + pay * bay) / denom) if denom > 0 else 0.0
    return math.hypot(pax - bax * h, pay - bay * h)


def _sd_diamond(px: float, py: float, rx: float, ry: float) -> float:
    """Exact-ish SDF for a horizontal diamond centered at (0, 0) with half-axes (rx, ry)."""
    ax, ay = abs(px), abs(py)
    # Distance to segment (0, ry) -> (rx, 0)
    d = _sd_segment(ax, ay, 0.0, ry, rx, 0.0)
    inside = (ax / rx + ay / ry) <= 1.0
    return -d if inside else d


def _blend(dst: tuple[float, float, float, float],
           src: tuple[float, float, float, float]) -> tuple[float, float, float, float]:
    sr, sg, sb, sa = src
    dr, dg, db, da = dst
    out_a = sa + da * (1.0 - sa)
    if out_a <= 1e-6:
        return 0.0, 0.0, 0.0, 0.0
    inv = 1.0 / out_a
    return (
        (sr * sa + dr * da * (1.0 - sa)) * inv,
        (sg * sa + dg * da * (1.0 - sa)) * inv,
        (sb * sa + db * da * (1.0 - sa)) * inv,
        out_a,
    )


def render_rgba(size: int) -> bytes:
    """Render a silky anti-aliased cyan->indigo tech emblem as straight RGBA bytes."""
    buf = bytearray(size * size * 4)
    aa = 1.35 / size
    # Geometry in normalized [-1, 1] space
    box_half = 0.90
    box_radius = 0.44
    stroke = 0.072

    for py_i in range(size):
        y = ((py_i + 0.5) / size) * 2.0 - 1.0
        row_offset = py_i * size * 4
        for px_i in range(size):
            x = ((px_i + 0.5) / size) * 2.0 - 1.0

            # 1. Squircle base with smooth diagonal cyan (#06b6d4) -> blue (#2563eb) -> indigo (#4f46e5)
            d_box = _sd_rounded_box(x, y, box_half, box_half, box_radius)
            box_alpha = _smoothstep(aa, -aa, d_box)
            if box_alpha <= 0.0:
                continue

            # Diagonal gradient coordinate t in [0, 1]
            t = _clamp((x + y + 1.8) / 3.6)
            if t < 0.48:
                u = t / 0.48
                r = 6 + (37 - 6) * u
                g = 182 + (99 - 182) * u
                b = 212 + (235 - 212) * u
            else:
                u = (t - 0.48) / 0.52
                r = 37 + (79 - 37) * u
                g = 99 + (70 - 99) * u
                b = 235 + (229 - 235) * u

            # Subtle top-left glass specular highlight
            spec = _clamp(1.0 - math.hypot(x + 0.42, y + 0.52) / 1.18) ** 2.1 * 0.24
            r = min(255.0, r + 255.0 * spec)
            g = min(255.0, g + 255.0 * spec)
            b = min(255.0, b + 255.0 * spec)

            pixel = (r, g, b, box_alpha)

            # 2. Delicate inner rim glow
            d_rim = abs(d_box + 0.045) - 0.018
            rim_a = _smoothstep(aa, -aa, d_rim) * 0.34 * box_alpha
            if rim_a > 0.0:
                pixel = _blend(pixel, (224.0, 242.0, 254.0, rim_a))

            # 3. Crisp layered skill prism icon (top filled diamond + two crisp lower chevrons)
            # Top filled rounded-feel diamond at y = -0.25
            d_top = _sd_diamond(x, y + 0.24, 0.50, 0.24) - 0.025
            top_a = _smoothstep(aa, -aa, d_top) * 0.96
            if top_a > 0.0:
                pixel = _blend(pixel, (255.0, 255.0, 255.0, top_a))

            # Middle chevron V: (-0.49, 0.02) -> (0, 0.26) -> (0.49, 0.02)
            d_mid = min(
                _sd_segment(x, y, -0.49, 0.02, 0.0, 0.26),
                _sd_segment(x, y, 0.0, 0.26, 0.49, 0.02),
            ) - stroke
            mid_a = _smoothstep(aa, -aa, d_mid) * 0.88
            if mid_a > 0.0:
                pixel = _blend(pixel, (224.0, 242.0, 254.0, mid_a))

            # Bottom chevron V: (-0.49, 0.28) -> (0, 0.52) -> (0.49, 0.28)
            d_bot = min(
                _sd_segment(x, y, -0.49, 0.28, 0.0, 0.52),
                _sd_segment(x, y, 0.0, 0.52, 0.49, 0.28),
            ) - stroke
            bot_a = _smoothstep(aa, -aa, d_bot) * 0.68
            if bot_a > 0.0:
                pixel = _blend(pixel, (186.0, 230.0, 253.0, bot_a))

            idx = row_offset + px_i * 4
            buf[idx] = int(_clamp(pixel[0], 0.0, 255.0))
            buf[idx + 1] = int(_clamp(pixel[1], 0.0, 255.0))
            buf[idx + 2] = int(_clamp(pixel[2], 0.0, 255.0))
            buf[idx + 3] = int(_clamp(pixel[3] * 255.0, 0.0, 255.0))
    return bytes(buf)


def encode_png(size: int, rgba: bytes | None = None) -> bytes:
    """Encode an RGBA square image to PNG bytes."""
    data = rgba if rgba is not None else render_rgba(size)
    stride = size * 4
    rows = bytearray()
    for y in range(size):
        rows.append(0)
        rows.extend(data[y * stride:(y + 1) * stride])

    def chunk(kind: bytes, payload: bytes) -> bytes:
        return struct.pack(">I", len(payload)) + kind + payload + struct.pack(">I", zlib.crc32(kind + payload) & 0xFFFFFFFF)

    return (
        b"\x89PNG\r\n\x1a\n"
        + chunk(b"IHDR", struct.pack(">IIBBBBB", size, size, 8, 6, 0, 0, 0))
        + chunk(b"IDAT", zlib.compress(bytes(rows), 6))
        + chunk(b"IEND", b"")
    )


def make_photo_image(master, size: int):
    """Create a Tkinter PhotoImage at the exact pixel size with full alpha anti-aliasing."""
    import tkinter as tk
    encoded = base64.b64encode(encode_png(size)).decode("ascii")
    return tk.PhotoImage(master=master, data=encoded, format="png")


def write_ico(path: Path, sizes: tuple[int, ...] = (16, 24, 32, 48, 64, 128, 256)) -> None:
    """Write a multi-resolution PNG-compressed Windows .ico file."""
    images = [(sz, encode_png(sz)) for sz in sizes]
    header = struct.pack("<HHH", 0, 1, len(images))
    offset = 6 + 16 * len(images)
    entries = bytearray()
    payloads = bytearray()
    for sz, png in images:
        dim = 0 if sz >= 256 else sz
        entries.extend(struct.pack("<BBBBHHII", dim, dim, 0, 0, 1, 32, len(png), offset))
        offset += len(png)
        payloads.extend(png)
    path.write_bytes(header + bytes(entries) + bytes(payloads))


if __name__ == "__main__":
    out = Path(__file__).with_name("app_icon.ico")
    write_ico(out)
    print(f"Wrote {out} ({out.stat().st_size} bytes)")
