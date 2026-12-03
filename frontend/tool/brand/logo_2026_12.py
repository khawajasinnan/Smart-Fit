"""Every SmartFit logo file from the user's logo (1 Dec 2026): a hot-pink rounded tile, an ink hanger and a
little stylist's head (white face, pink eyes, ink bun). Source: smartfit_logo_2026-12-01.png (1024 px).

    backend\\.venv-cpu\\Scripts\\python frontend\\tool\\brand\\logo_2026_12.py
    cd frontend && dart run flutter_launcher_icons      (Android + iOS launcher icons from assets/icon/)

Writes: the in-app mark (assets/images/smartfit_mark.png), the launcher icon sources (assets/icon/), the
Android and iOS launch-screen logos, the web favicon and icons, and the admin panel's logo.
"""

from __future__ import annotations

from pathlib import Path

from PIL import Image

HERE = Path(__file__).resolve().parent
FRONTEND = HERE.parents[1]
REPO = FRONTEND.parent
SOURCE = HERE / "smartfit_logo_2026-12-01.png"
PINK = (0xF4, 0x3F, 0x9C, 255)

# Android adaptive icons are masked to a circle (or squircle) of about 61% of the canvas: the logo's art
# (bun to hanger) is 70% of the tile, so the tile is drawn at 82% on the pink background.
ADAPTIVE_SCALE = 0.82
MASKABLE_SCALE = 0.86  # web maskable icons: safe zone is a circle of 80%


def square(logo: Image.Image) -> Image.Image:
    """The tile with its rounded corners filled pink: a full square (iOS and the app round it themselves)."""
    bg = Image.new("RGBA", logo.size, PINK)
    bg.alpha_composite(logo)
    return bg


def inset(full: Image.Image, scale: float, size: int, transparent: bool) -> Image.Image:
    canvas = Image.new("RGBA", (size, size), (0, 0, 0, 0) if transparent else PINK)
    inner = round(size * scale)
    canvas.alpha_composite(full.resize((inner, inner), Image.LANCZOS), ((size - inner) // 2, (size - inner) // 2))
    return canvas


def save(img: Image.Image, path: Path, size: int | None = None) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    out = img.resize((size, size), Image.LANCZOS) if size else img
    out.save(path, optimize=True)
    print(f"{path.relative_to(REPO)} {out.size[0]}px")


def main() -> None:
    logo = Image.open(SOURCE).convert("RGBA")
    full = square(logo)

    save(full, FRONTEND / "assets/images/smartfit_mark.png", 512)  # SFLogoMark clips the corners itself
    save(full.convert("RGB"), FRONTEND / "assets/icon/app_icon.png", 1024)
    save(inset(full, ADAPTIVE_SCALE, 1024, transparent=True), FRONTEND / "assets/icon/app_icon_foreground.png")

    # the launch screens: the rounded tile at 96 dp / pt, centred (launch_background.xml, LaunchScreen.storyboard)
    for folder, px in (("mdpi", 96), ("hdpi", 144), ("xhdpi", 192), ("xxhdpi", 288), ("xxxhdpi", 384)):
        save(logo, FRONTEND / f"android/app/src/main/res/drawable-{folder}/launch_logo.png", px)
    for name, px in (("LaunchImage.png", 96), ("LaunchImage@2x.png", 192), ("LaunchImage@3x.png", 288)):
        save(logo, FRONTEND / f"ios/Runner/Assets.xcassets/LaunchImage.imageset/{name}", px)

    save(logo, FRONTEND / "web/favicon.png", 64)
    save(logo, FRONTEND / "web/icons/Icon-192.png", 192)
    save(logo, FRONTEND / "web/icons/Icon-512.png", 512)
    save(inset(full, MASKABLE_SCALE, 512, transparent=False), FRONTEND / "web/icons/Icon-maskable-512.png")
    save(inset(full, MASKABLE_SCALE, 192, transparent=False), FRONTEND / "web/icons/Icon-maskable-192.png")

    save(logo, REPO / "admin-panel/public/logo.png", 256)
    save(logo, REPO / "docs/brand/smartfit-logo.png", 1024)


if __name__ == "__main__":
    main()
