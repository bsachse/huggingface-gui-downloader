"""Generate crisp multi-resolution Windows (.ico) and macOS Retina (.icns) app icons."""

from __future__ import annotations

from pathlib import Path
from PIL import Image, ImageDraw


def _render_master_icon(base_size: int = 1024) -> Image.Image:
    scale = base_size / 256.0
    img = Image.new("RGBA", (base_size, base_size), (0, 0, 0, 0))
    draw = ImageDraw.Draw(img)

    pad = int(round(14 * scale))
    draw.rounded_rectangle(
        [pad, pad, base_size - pad, base_size - pad],
        radius=int(round(56 * scale)),
        fill=(245, 158, 11, 255),
        outline=(217, 119, 6, 255),
        width=max(2, int(round(6 * scale))),
    )

    dark = (17, 24, 39, 255)
    cx = base_size // 2
    stroke = max(4, int(round(24 * scale)))

    top_y = int(round(62 * scale))
    shaft_end_y = int(round(150 * scale))
    tip_y = int(round(156 * scale))
    wing_dx = int(round(48 * scale))
    wing_y = int(round(112 * scale))
    tray_y = int(round(192 * scale))
    tray_dx = int(round(62 * scale))

    draw.line([(cx, top_y), (cx, shaft_end_y)], fill=dark, width=stroke)
    draw.line([(cx - wing_dx, wing_y), (cx, tip_y)], fill=dark, width=stroke)
    draw.line([(cx + wing_dx, wing_y), (cx, tip_y)], fill=dark, width=stroke)

    r = stroke // 2
    for px, py in [(cx, top_y), (cx, tip_y), (cx - wing_dx, wing_y), (cx + wing_dx, wing_y)]:
        draw.ellipse([px - r, py - r, px + r, py + r], fill=dark)

    draw.line([(cx - tray_dx, tray_y), (cx + tray_dx, tray_y)], fill=dark, width=stroke)
    for px, py in [(cx - tray_dx, tray_y), (cx + tray_dx, tray_y)]:
        draw.ellipse([px - r, py - r, px + r, py + r], fill=dark)

    return img


def build_ico(output_path: Path) -> Path:
    output_path.parent.mkdir(parents=True, exist_ok=True)
    img = _render_master_icon(256)
    sizes = [(16, 16), (24, 24), (32, 32), (48, 48), (64, 64), (128, 128), (256, 256)]
    img.save(output_path, format="ICO", sizes=sizes)
    return output_path


def build_icns(output_path: Path) -> Path:
    output_path.parent.mkdir(parents=True, exist_ok=True)
    img = _render_master_icon(1024)
    img.save(output_path, format="ICNS")
    return output_path


if __name__ == "__main__":
    root = Path(__file__).resolve().parents[1]
    ico = build_ico(root / "assets" / "app_icon.ico")
    icns = build_icns(root / "assets" / "app_icon.icns")
    print(f"Generated icons:\n  Windows: {ico}\n  macOS:   {icns}")
