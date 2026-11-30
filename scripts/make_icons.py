#!/usr/bin/env python3
"""Generate crisp dark-and-teal PNG extension icons using Python stdlib only."""
import os
import struct
import zlib


def write_png(path, w, h, rgba_rows):
    def chunk(tag, data):
        return (
            struct.pack(">I", len(data))
            + tag
            + data
            + struct.pack(">I", zlib.crc32(tag + data) & 0xFFFFFFFF)
        )

    raw = b"".join(b"\x00" + bytes(row) for row in rgba_rows)
    ihdr = struct.pack(">IIBBBBB", w, h, 8, 6, 0, 0, 0)
    png = (
        b"\x89PNG\r\n\x1a\n"
        + chunk(b"IHDR", ihdr)
        + chunk(b"IDAT", zlib.compress(raw, 9))
        + chunk(b"IEND", b"")
    )
    with open(path, "wb") as f:
        f.write(png)


def render_icon(size):
    bg = (11, 11, 12, 255)
    ring = (10, 186, 181, 255)
    bar_hi = (45, 212, 191, 255)
    trans = (0, 0, 0, 0)

    cx = (size - 1) / 2.0
    cy = (size - 1) / 2.0
    r_outer = size * 0.47
    r_inner = size * 0.41

    # Five centered vertical voice-wave bars (normalized x center, half-height)
    bars = [
        (0.26, 0.12),
        (0.38, 0.22),
        (0.50, 0.30),
        (0.62, 0.22),
        (0.74, 0.12),
    ]
    bar_w = max(1.0, size * 0.065)

    rows = []
    for y in range(size):
        row = bytearray()
        ny = (y - cy) / size
        for x in range(size):
            dx = x - cx
            dy = y - cy
            dist = (dx * dx + dy * dy) ** 0.5
            if dist > r_outer:
                px = trans
            elif dist >= r_inner:
                px = ring
            else:
                px = bg
                nx = x / size
                for bx, bh in bars:
                    if abs(nx - bx) * size <= bar_w * 0.6 and abs(ny) <= bh:
                        px = bar_hi if bx == 0.50 else ring
                        break
            row.extend(px)
        rows.append(row)
    return rows


if __name__ == "__main__":
    out_dir = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "extension", "icons")
    os.makedirs(out_dir, exist_ok=True)
    for sz in (16, 48, 128):
        write_png(os.path.join(out_dir, f"icon{sz}.png"), sz, sz, render_icon(sz))
    print("Generated extension icons: 16, 48, 128")
