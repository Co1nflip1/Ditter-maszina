"""Named RGB palette presets, custom palette storage, and preview helpers."""

from __future__ import annotations

import json
import re
from pathlib import Path

from PIL import Image, ImageDraw

SUPPORTED_PALETTE_SIZES = (2, 4, 8, 12, 16)
CUSTOM_PALETTE_DIR = Path("palettes") / "custom"
CUSTOM_PALETTE_PREFIX = "custom/"
_SAFE_NAME_PATTERN = re.compile(r"^[A-Za-z0-9_-]+$")

PALETTE_PRESETS: dict[str, list[tuple[int, int, int]]] = {
    "night_sunset": [
        (4, 7, 20),
        (10, 22, 46),
        (18, 46, 87),
        (32, 78, 132),
        (49, 130, 184),
        (38, 20, 64),
        (78, 38, 105),
        (108, 29, 85),
        (174, 45, 116),
        (231, 126, 160),
        (60, 35, 32),
        (218, 95, 45),
        (245, 185, 82),
        (45, 48, 60),
        (105, 111, 128),
        (248, 224, 190),
    ],
    "grayscale": [
        (0, 0, 0),
        (24, 24, 24),
        (48, 48, 48),
        (72, 72, 72),
        (96, 96, 96),
        (120, 120, 120),
        (144, 144, 144),
        (168, 168, 168),
        (192, 192, 192),
        (216, 216, 216),
        (255, 255, 255),
    ],
    "blue_magenta": [
        (3, 8, 24),
        (7, 22, 54),
        (13, 46, 98),
        (22, 83, 150),
        (40, 136, 190),
        (46, 28, 88),
        (82, 36, 126),
        (128, 37, 126),
        (183, 48, 138),
        (230, 94, 164),
        (255, 170, 204),
    ],
    "green_monochrome": [
        (0, 8, 4),
        (4, 22, 10),
        (8, 44, 18),
        (14, 74, 30),
        (24, 112, 44),
        (48, 156, 70),
        (91, 199, 105),
        (156, 230, 148),
        (219, 255, 210),
    ],
    "warm_retro": [
        (28, 16, 10),
        (56, 29, 18),
        (92, 42, 26),
        (133, 47, 32),
        (174, 66, 38),
        (214, 98, 46),
        (239, 145, 62),
        (247, 190, 88),
        (250, 222, 147),
        (255, 242, 202),
    ],
}


def _ensure_custom_palette_dir() -> None:
    CUSTOM_PALETTE_DIR.mkdir(parents=True, exist_ok=True)


def _custom_palette_path(name: str) -> Path:
    return CUSTOM_PALETTE_DIR / f"{name}.json"


def _normalize_custom_name(name: str) -> str:
    normalized = name.removeprefix(CUSTOM_PALETTE_PREFIX).strip()
    if not normalized:
        raise ValueError("Palette name must not be empty.")
    if not _SAFE_NAME_PATTERN.fullmatch(normalized):
        raise ValueError(
            "Palette name may only contain letters, numbers, underscore, and dash."
        )
    return normalized


def _validate_colors(colors: list[tuple[int, int, int]] | list[list[int]]) -> list[tuple[int, int, int]]:
    if not 2 <= len(colors) <= 32:
        raise ValueError("Custom palette must contain 2 to 32 colors.")

    validated = []
    for color in colors:
        if len(color) != 3:
            raise ValueError("Each palette color must contain exactly 3 RGB values.")
        rgb = []
        for value in color:
            if not isinstance(value, int) or not 0 <= value <= 255:
                raise ValueError("Palette color values must be integers from 0 to 255.")
            rgb.append(value)
        validated.append(tuple(rgb))
    return validated


def load_custom_palettes() -> dict[str, list[tuple[int, int, int]]]:
    """Load all valid custom palettes from disk."""
    _ensure_custom_palette_dir()
    palettes = {}
    for path in sorted(CUSTOM_PALETTE_DIR.glob("*.json")):
        try:
            data = json.loads(path.read_text(encoding="utf-8"))
            name = _normalize_custom_name(str(data.get("name", path.stem)))
            colors = _validate_colors(data.get("colors", []))
        except (OSError, json.JSONDecodeError, TypeError, ValueError):
            continue
        palettes[name] = colors
    return palettes


def save_custom_palette(name: str, colors: list[tuple[int, int, int]]) -> None:
    """Validate and save a custom palette as JSON."""
    _ensure_custom_palette_dir()
    normalized = _normalize_custom_name(name)
    validated = _validate_colors(colors)
    data = {
        "name": normalized,
        "colors": [list(color) for color in validated],
    }
    _custom_palette_path(normalized).write_text(
        json.dumps(data, indent=4),
        encoding="utf-8",
    )


def delete_custom_palette(name: str) -> None:
    """Delete a custom palette if it exists."""
    normalized = _normalize_custom_name(name)
    path = _custom_palette_path(normalized)
    if path.exists():
        path.unlink()


def list_palette_names() -> list[str]:
    """Return available built-in and custom palette names."""
    custom_names = [
        f"{CUSTOM_PALETTE_PREFIX}{name}" for name in load_custom_palettes()
    ]
    return [*PALETTE_PRESETS, *custom_names]


def list_palette_sizes() -> list[int]:
    """Return supported palette sizes."""
    return list(SUPPORTED_PALETTE_SIZES)


def get_palette(name: str, size: int) -> list[tuple[int, int, int]]:
    """Return a named palette reduced to a supported number of RGB colors."""
    custom_palettes = load_custom_palettes()
    custom_name = name.removeprefix(CUSTOM_PALETTE_PREFIX)

    if name in PALETTE_PRESETS:
        preset = PALETTE_PRESETS[name]
    elif custom_name in custom_palettes:
        preset = custom_palettes[custom_name]
    else:
        raise ValueError(
            f"Unknown palette preset: {name}. "
            f"Use one of: {', '.join(list_palette_names())}."
        )
    if size not in SUPPORTED_PALETTE_SIZES:
        raise ValueError(
            f"Invalid palette size: {size}. "
            f"Use one of: {', '.join(str(value) for value in SUPPORTED_PALETTE_SIZES)}."
        )

    if size >= len(preset):
        return list(preset)
    if size == 1:
        return [preset[0]]

    indexes = [
        round(index * (len(preset) - 1) / (size - 1))
        for index in range(size)
    ]
    return [preset[index] for index in indexes]


def get_palette_kind(name: str) -> str:
    """Return whether the selected palette is built-in or custom."""
    if name in PALETTE_PRESETS:
        return "built-in"
    custom_name = name.removeprefix(CUSTOM_PALETTE_PREFIX)
    if custom_name in load_custom_palettes():
        return "custom"
    raise ValueError(f"Unknown palette preset: {name}.")


def save_palette_preview(
    palette: list[tuple[int, int, int]],
    path: str,
    block_width: int = 48,
    block_height: int = 48,
) -> None:
    """Save a horizontal strip preview of the selected palette."""
    image = Image.new("RGB", (len(palette) * block_width, block_height), "black")
    draw = ImageDraw.Draw(image)
    for index, color in enumerate(palette):
        left = index * block_width
        draw.rectangle(
            (left, 0, left + block_width - 1, block_height - 1),
            fill=color,
        )
    image.save(path)
