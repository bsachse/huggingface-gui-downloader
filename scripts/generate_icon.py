"""Generate a crisp multi-resolution Windows .ico file for PyInstaller."""

from __future__ import annotations

from pathlib import Path
from PIL import Image, ImageDraw


def build_ico(output_path: Path) -> Path:
    output_path.parent.mkdir(parents=True, exist_ok=True)
    base_size = 256
    img = Image.new("RGBA", (base_size, base_size), (0, 0, 0, 0))
    draw = ImageDraw.Draw(img)

    # Rounded amber-orange card background
    pad = 14
    draw.rounded_rectangle(
        [pad, pad, base_size - pad, base_size - pad],
        radius=56,
        fill=(245, 158, 11, 255),
        outline=(217, 119, 6, 255),
        width=6,
    )

    # Bold dark download arrow + tray
    dark = (17, 24, 39, 255)
    cx = base_size // 2
    stroke = 24

    # Vertical shaft
    draw.line([(cx, 62), (cx, 150)], fill=dark, width=stroke)
    # Arrowhead wings
    draw.line([(cx - 48, 112), (cx, 156)], fill=dark, width=stroke)
    draw.line([(cx + 48, 112), (cx, 156)], fill=dark, width=stroke)
    # Rounded joints
    r = stroke // 2
    for px, py in [(cx, 62), (cx, 156), (cx - 48, 112), (cx + 48, 112)]:
        draw.ellipse([px - r, py - r, px + r, py + r], fill=dark)

    # Bottom tray bar
    tray_y = 192
    draw.line([(cx - 62, tray_y), (cx + 62, tray_y)], fill=dark, width=stroke)
    for px, py in [(cx - 62, tray_y), (cx + 62, tray_y)]:
        draw.ellipse([px - r, py - r, px + r, py + r], fill=dark)

    sizes = [(16, 16), (24, 24), (32, 32), (48, 48), (64, 64), (128, 128), (256, 256)]
    img.save(output_path, format="ICO", sizes=sizes)
    return output_path


if __name__ == "__main__":
    root = Path(__file__).resolve().parents[1]
    ico = build_ico(root / "assets" / "app_icon.ico")
    print(f"Generated icon: {ico}")
