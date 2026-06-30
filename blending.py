"""Mask-based blending helpers."""

from __future__ import annotations

from PIL import Image, ImageFilter


def prepare_mask(
    mask: Image.Image,
    size: tuple[int, int],
    blur_radius: float = 12.0,
) -> Image.Image:
    """Convert, resize, and soften a mask for compositing."""
    prepared_mask = mask.convert("L").resize(size, Image.Resampling.LANCZOS)
    if blur_radius > 0:
        prepared_mask = prepared_mask.filter(ImageFilter.GaussianBlur(blur_radius))
    return prepared_mask


def blend_with_mask(
    first: Image.Image,
    second: Image.Image,
    mask: Image.Image,
    blur_radius: float = 12.0,
) -> Image.Image:
    """Blend two same-sized images; white mask areas select ``first``."""
    if first.size != second.size:
        raise ValueError("Images to blend must have the same dimensions")

    prepared_mask = prepare_mask(mask, first.size, blur_radius)
    return Image.composite(first, second, prepared_mask)
