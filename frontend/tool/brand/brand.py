"""Write the rendered SmartFit mark into every icon file the app ships.

    python brand.py <rendered_dir> <frontend_dir>      (called by render_brand.mjs)
"""

import sys
from pathlib import Path

from PIL import Image

src, fe = Path(sys.argv[1]), Path(sys.argv[2])
INK = (0x5B, 0x21, 0xB6)  # deep violet tile (25 Nov 2026)


def load(name):
    return Image.open(src / f"{name}.png").convert("RGBA")


def save(img, path, size=None, rgb=False):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    if size:
        img = img.resize((size, size), Image.LANCZOS)
    if rgb:
        flat = Image.new("RGB", img.size, INK)
        flat.paste(img, mask=img.getchannel("A"))
        img = flat
    img.save(path, optimize=True)
    print("wrote", path.relative_to(fe) if path.is_relative_to(fe) else path, img.size)


mark, icon, fg, maskable, splash = load("mark"), load("app_icon"), load("app_icon_foreground"), load("maskable"), load("launch_logo")

# in-app logo and the launcher sources (flutter_launcher_icons reads assets/icon/)
save(mark, fe / "assets/images/smartfit_mark.png")
save(icon, fe / "assets/icon/app_icon.png", rgb=True)
save(fg, fe / "assets/icon/app_icon_foreground.png")

# web
save(mark, fe / "web/favicon.png", 64)
save(mark, fe / "web/icons/Icon-192.png", 192)
save(mark, fe / "web/icons/Icon-512.png", 512)
save(maskable, fe / "web/icons/Icon-maskable-192.png", 192)
save(maskable, fe / "web/icons/Icon-maskable-512.png", 512)

# Android splash logo, per density (96 dp)
for folder, px in {"mdpi": 96, "hdpi": 144, "xhdpi": 192, "xxhdpi": 288, "xxxhdpi": 384}.items():
    save(splash, fe / f"android/app/src/main/res/drawable-{folder}/launch_logo.png", px)

# Windows .ico and the macOS app icon set
ico = fe / "windows/runner/resources/app_icon.ico"
mark.save(ico, sizes=[(16, 16), (24, 24), (32, 32), (48, 48), (64, 64), (128, 128), (256, 256)])
print("wrote", ico.relative_to(fe))
mac = fe / "macos/Runner/Assets.xcassets/AppIcon.appiconset"
for px in (16, 32, 64, 128, 256, 512, 1024):
    if (mac / f"app_icon_{px}.png").exists():
        save(mark, mac / f"app_icon_{px}.png", px)

# brand files kept with the docs (local only)
docs = fe.parent / "docs" / "brand"
if docs.exists():
    save(mark, docs / "smartfit_mark.png", 512)
    (docs / "smartfit_mark.svg").write_text((Path(__file__).parent / "smartfit_mark.svg").read_text(encoding="utf-8"), encoding="utf-8")
