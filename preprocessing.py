"""Input image preprocessing controls used before dithering."""

from __future__ import annotations

from PIL import Image, ImageEnhance


def preprocess_image(
    image: Image.Image,
    brightness: float = 1.0,
    contrast: float = 1.0,
    gamma: float = 1.0,
    saturation: float = 1.0,
) -> Image.Image:
    """Apply user-controlled source adjustments and return an RGB image."""
    result = image.convert("RGB")
    result = ImageEnhance.Brightness(result).enhance(brightness)
    result = ImageEnhance.Contrast(result).enhance(contrast)

    safe_gamma = max(gamma, 0.01)
    gamma_table = [
        int(round(255 * ((value / 255) ** (1.0 / safe_gamma))))
        for value in range(256)
    ]
    result = result.point(gamma_table * 3)

    result = ImageEnhance.Color(result).enhance(saturation)
    return result.convert("RGB")
