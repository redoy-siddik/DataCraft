"""Generate multi-size Windows icon (.ico) and PNG icon from branding/logo.jpg."""

from __future__ import annotations

from pathlib import Path

from PIL import Image

ICON_SIZES = [(16, 16), (24, 24), (32, 32), (48, 48), (64, 64), (128, 128), (256, 256)]


def make_icons(repo_root: Path | None = None) -> tuple[Path, Path]:
    """Create ``packaging/icon.ico`` and ``packaging/icon.png`` (512x512)."""
    root = repo_root or Path(__file__).resolve().parent.parent
    src = root / "branding" / "logo.jpg"
    out_dir = root / "packaging"
    out_dir.mkdir(parents=True, exist_ok=True)

    if not src.is_file():
        raise FileNotFoundError(f"Logo not found: {src}")

    img = Image.open(src).convert("RGBA")
    # Center on a square white tile so non-square logos never distort.
    side = max(img.width, img.height)
    square = Image.new("RGBA", (side, side), (255, 255, 255, 255))
    offset = ((side - img.width) // 2, (side - img.height) // 2)
    square.paste(img, offset, img)

    png_path = out_dir / "icon.png"
    ico_path = out_dir / "icon.ico"

    square.resize((512, 512), Image.Resampling.LANCZOS).save(png_path, format="PNG")
    square.resize((256, 256), Image.Resampling.LANCZOS).save(
        ico_path,
        format="ICO",
        sizes=ICON_SIZES,
    )
    return ico_path, png_path


if __name__ == "__main__":
    ico, png = make_icons()
    print(f"Generated {ico} and {png}")
