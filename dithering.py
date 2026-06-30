"""Palette-based RGB dithering algorithms using Pillow and NumPy."""

from __future__ import annotations

import numpy as np
from PIL import Image

from palettes import get_palette

RGB_PALETTE = np.array(get_palette("night_sunset", 16), dtype=np.float32)

_BAYER_8X8 = np.array(
    [
        [0, 48, 12, 60, 3, 51, 15, 63],
        [32, 16, 44, 28, 35, 19, 47, 31],
        [8, 56, 4, 52, 11, 59, 7, 55],
        [40, 24, 36, 20, 43, 27, 39, 23],
        [2, 50, 14, 62, 1, 49, 13, 61],
        [34, 18, 46, 30, 33, 17, 45, 29],
        [10, 58, 6, 54, 9, 57, 5, 53],
        [42, 26, 38, 22, 41, 25, 37, 21],
    ],
    dtype=np.float32,
)


def _luminance(colors: np.ndarray) -> np.ndarray:
    return colors[..., 0] * 0.2126 + colors[..., 1] * 0.7152 + colors[..., 2] * 0.0722


def _palette_array(
    palette: list[tuple[int, int, int]] | np.ndarray | None,
) -> np.ndarray:
    if palette is None:
        return RGB_PALETTE
    return np.asarray(palette, dtype=np.float32)


def _nearest_color(pixel: np.ndarray, palette: np.ndarray) -> np.ndarray:
    """Select a nearest color without introducing bright colors in shadows."""
    candidates = palette
    if _luminance(pixel) < 90:
        dark_candidates = palette[_luminance(palette) <= 150]
        if len(dark_candidates) > 0:
            candidates = dark_candidates
    distances = np.sum((candidates - pixel) ** 2, axis=1)
    return candidates[np.argmin(distances)]


def _map_to_palette(
    pixels: np.ndarray,
    palette: np.ndarray,
    luminance_source: np.ndarray | None = None,
) -> np.ndarray:
    """Map RGB pixels to nearest luminance-aware colors in bounded chunks."""
    flat = pixels.reshape(-1, 3)
    source = pixels if luminance_source is None else luminance_source
    source_flat = source.reshape(-1, 3)
    mapped = np.empty_like(flat)
    palette_luminance = _luminance(palette)
    chunk_size = 65_536
    for start in range(0, len(flat), chunk_size):
        chunk = flat[start : start + chunk_size]
        distances = np.sum(
            (chunk[:, np.newaxis, :] - palette[np.newaxis, :, :]) ** 2,
            axis=2,
        )
        dark_pixels = _luminance(source_flat[start : start + chunk_size]) < 90
        bright_colors = palette_luminance > 150
        if np.any(dark_pixels) and np.any(~bright_colors):
            distances[np.ix_(dark_pixels, bright_colors)] = np.inf
        mapped[start : start + chunk_size] = palette[np.argmin(distances, axis=1)]
    return mapped.reshape(pixels.shape)


def floyd_steinberg(
    image: Image.Image,
    palette: list[tuple[int, int, int]] | np.ndarray | None = None,
    error_strength: float = 0.6,
) -> Image.Image:
    """Dither an image in RGB using Floyd-Steinberg error diffusion."""
    palette_array = _palette_array(palette)
    pixels = np.asarray(image.convert("RGB"), dtype=np.float32).copy()
    height, width, _ = pixels.shape

    for y in range(height):
        for x in range(width):
            old_color = pixels[y, x].copy()
            new_color = _nearest_color(old_color, palette_array)
            pixels[y, x] = new_color
            error = (old_color - new_color) * error_strength

            if x + 1 < width:
                pixels[y, x + 1] += error * 7.0 / 16.0
            if y + 1 < height:
                if x > 0:
                    pixels[y + 1, x - 1] += error * 3.0 / 16.0
                pixels[y + 1, x] += error * 5.0 / 16.0
                if x + 1 < width:
                    pixels[y + 1, x + 1] += error / 16.0

    return Image.fromarray(np.clip(pixels, 0, 255).astype(np.uint8), mode="RGB")


def bayer_8x8(
    image: Image.Image,
    palette: list[tuple[int, int, int]] | np.ndarray | None = None,
    strength: float = 18.0,
) -> Image.Image:
    """Dither an RGB image with an 8x8 Bayer pattern and the shared palette."""
    palette_array = _palette_array(palette)
    pixels = np.asarray(image.convert("RGB"), dtype=np.float32)
    height, width, _ = pixels.shape
    tiled = np.tile(_BAYER_8X8, ((height + 7) // 8, (width + 7) // 8))
    offsets = ((tiled[:height, :width] + 0.5) / 64.0 - 0.5) * strength
    adjusted = np.clip(pixels + offsets[:, :, np.newaxis], 0, 255)
    result = _map_to_palette(adjusted, palette_array, luminance_source=pixels)
    return Image.fromarray(result.astype(np.uint8), mode="RGB")


def quantize_to_palette(
    image: Image.Image,
    palette: list[tuple[int, int, int]] | np.ndarray | None = None,
) -> Image.Image:
    """Map an image to the shared palette without adding a dither pattern."""
    palette_array = _palette_array(palette)
    pixels = np.asarray(image.convert("RGB"), dtype=np.float32)
    result = _map_to_palette(pixels, palette_array)
    return Image.fromarray(result.astype(np.uint8), mode="RGB")
