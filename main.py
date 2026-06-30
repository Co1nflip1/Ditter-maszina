"""Run the configurable base/override dithering workflow."""

from datetime import datetime
from pathlib import Path
import shutil

import numpy as np
from PIL import Image

from dithering import bayer_8x8, floyd_steinberg, quantize_to_palette
from layers import (
    PROJECT_PATH,
    create_default_layer_project,
    load_layer_project,
    resize_layer_masks,
    save_layer_project,
)
from palettes import get_palette, get_palette_kind, save_palette_preview
from preprocessing import preprocess_image

INPUT_PATH = Path("inputs/input.jpg")
MASK_PATH = Path("masks/override_mask.png")
OUTPUT_DIR = Path("outputs")
LATEST_OUTPUT_DIR = OUTPUT_DIR / "latest"
RUNS_OUTPUT_DIR = OUTPUT_DIR / "runs"
FINAL_OUTPUT_MODE = "soft"

OUTPUT_FILENAMES = (
    "preprocessed.png",
    "final_soft.png",
    "final_quantized.png",
    "output.png",
    "palette_preview.png",
    "used_mask.png",
)


def run_algorithm(
    name: str,
    image: Image.Image,
    floyd_error_strength: float = 0.6,
    bayer_strength: float = 18.0,
    palette: list[tuple[int, int, int]] | None = None,
) -> Image.Image:
    """Process an image with one of the supported dithering algorithms."""
    if name == "bayer":
        return bayer_8x8(image, palette=palette, strength=bayer_strength)
    if name == "floyd":
        return floyd_steinberg(
            image,
            palette=palette,
            error_strength=floyd_error_strength,
        )
    raise ValueError(f"Unknown algorithm: {name}")


def print_unique_colors(filename: Path) -> None:
    """Print the number of distinct RGB colors in a saved image."""
    with Image.open(filename) as image:
        pixels = np.asarray(image.convert("RGB"))
        count = len(np.unique(pixels.reshape(-1, 3), axis=0))
    print(f"{filename}: {count} unique colors")


def process_images(
    base_algorithm: str = "bayer",
    override_algorithm: str = "floyd",
    final_output_mode: str = "soft",
    floyd_error_strength: float = 0.6,
    bayer_strength: float = 18.0,
    mask_blur_radius: float = 8.0,
    brightness: float = 1.0,
    contrast: float = 1.0,
    gamma: float = 1.0,
    saturation: float = 1.0,
    palette_name: str = "night_sunset",
    palette_size: int = 16,
    mask_saved_from_gui_painter: bool = False,
    mask_painter_brush_size: int = 40,
    mask_painter_brush_opacity: float = 1.0,
    mask_overlay_visible: bool = True,
    progress_callback=None,
) -> dict[str, Path]:
    """Run the pipeline and return its historical and latest output paths."""
    def report_progress(percent: int, stage: str) -> None:
        if progress_callback is not None:
            progress_callback(max(0, min(100, int(percent))), stage)

    report_progress(0, "Starting processing")
    for directory in (
        INPUT_PATH.parent,
        MASK_PATH.parent,
        LATEST_OUTPUT_DIR,
        RUNS_OUTPUT_DIR,
    ):
        directory.mkdir(parents=True, exist_ok=True)

    if not INPUT_PATH.is_file():
        raise SystemExit("Missing inputs/input.jpg")
    if final_output_mode not in ("soft", "quantized"):
        raise ValueError(
            f"Unknown final output mode: {final_output_mode}. "
            "Use 'soft' or 'quantized'."
        )
    report_progress(10, "Loading input")
    palette = get_palette(palette_name, palette_size)
    palette_kind = get_palette_kind(palette_name)

    timestamp = datetime.now()
    folder_name = timestamp.strftime("run_%Y-%m-%d_%H-%M-%S")
    run_output_dir = RUNS_OUTPUT_DIR / folder_name
    suffix = 1
    while run_output_dir.exists():
        run_output_dir = RUNS_OUTPUT_DIR / f"{folder_name}_{suffix:02d}"
        suffix += 1
    run_output_dir.mkdir()

    preprocessed_path = run_output_dir / "preprocessed.png"
    final_soft_path = run_output_dir / "final_soft.png"
    final_quantized_path = run_output_dir / "final_quantized.png"
    output_path = run_output_dir / "output.png"
    palette_preview_path = run_output_dir / "palette_preview.png"
    used_mask_path = run_output_dir / "used_mask.png"
    run_layers_dir = run_output_dir / "layers"
    run_layers_dir.mkdir()

    print(f"Fallback base algorithm: {base_algorithm}")
    print(f"Fallback override algorithm: {override_algorithm}")
    print(f"Floyd error strength: {floyd_error_strength}")
    print(f"Bayer strength: {bayer_strength}")
    print(f"Mask blur radius: {mask_blur_radius}")
    print(f"Brightness: {brightness}")
    print(f"Contrast: {contrast}")
    print(f"Gamma: {gamma}")
    print(f"Saturation: {saturation}")
    print(f"Palette preset: {palette_name}")
    print(f"Palette size: {palette_size}")
    print(f"Palette type: {palette_kind}")
    print(f"Final output mode: {final_output_mode}")
    print(f"Input image: {INPUT_PATH}")
    print(f"Layer project: {PROJECT_PATH}")
    print(f"Run output directory: {run_output_dir}")

    with Image.open(INPUT_PATH) as source:
        report_progress(20, "Preprocessing image")
        preprocessed = preprocess_image(
            source,
            brightness=brightness,
            contrast=contrast,
            gamma=gamma,
            saturation=saturation,
        )
        preprocessed.save(preprocessed_path)

        if PROJECT_PATH.is_file():
            project = load_layer_project(PROJECT_PATH)
        else:
            project = create_default_layer_project(
                INPUT_PATH,
                base_algorithm,
                override_algorithm,
                MASK_PATH,
            )
            save_layer_project(PROJECT_PATH, project)
        resize_layer_masks(project, preprocessed.size)
        save_layer_project(PROJECT_PATH, project)

        final_soft = preprocessed.copy()
        final_soft.save(run_layers_dir / "base_output.png")
        used_mask = Image.new("L", preprocessed.size, 0)
        algorithm_layers = [
            layer
            for layer in project["layers"]
            if layer.get("type") == "algorithm"
        ]

        report_progress(35, "Generating layer outputs")
        layer_count = max(1, len(algorithm_layers))
        for index, layer in enumerate(algorithm_layers):
            layer_progress = 35 + int((index / layer_count) * 25)
            report_progress(
                layer_progress,
                f"Generating layer {index + 1} of {layer_count}: {layer['name']}",
            )
            layer_output = run_algorithm(
                layer["algorithm"],
                preprocessed,
                floyd_error_strength,
                bayer_strength,
                palette,
            )
            layer_output_path = run_layers_dir / f"{layer['id']}_output.png"
            layer_mask_path = run_layers_dir / f"{layer['id']}_mask.png"
            layer_output.save(layer_output_path)

            mask_path = layer.get("mask_path")
            if mask_path and Path(mask_path).is_file():
                with Image.open(mask_path) as layer_mask_source:
                    layer_mask = layer_mask_source.convert("L").resize(
                        preprocessed.size,
                        Image.Resampling.LANCZOS,
                    )
            else:
                layer_mask = Image.new("L", preprocessed.size, 0)
            layer_mask.save(layer_mask_path)
            if not layer.get("visible", True):
                continue
            opacity = max(0.0, min(1.0, float(layer.get("opacity", 1.0))))
            effective_mask = layer_mask.point(lambda value: int(value * opacity))
            used_mask = Image.fromarray(
                np.maximum(np.asarray(used_mask), np.asarray(effective_mask)).astype(
                    np.uint8
                ),
                mode="L",
            )
            final_soft = Image.composite(layer_output, final_soft, effective_mask)

        report_progress(60, "Compositing layers")
        used_mask.save(used_mask_path)
        final_soft.save(final_soft_path)

        report_progress(75, "Final quantization")
        final_quantized = quantize_to_palette(final_soft, palette=palette)
        final_quantized.save(final_quantized_path)
        save_palette_preview(palette, str(palette_preview_path))

    selected_final_path = (
        final_soft_path if final_output_mode == "soft" else final_quantized_path
    )
    shutil.copy2(selected_final_path, output_path)

    report_progress(85, "Saving output history")
    settings_path = run_output_dir / "settings.txt"
    settings_path.write_text(
        "\n".join(
            (
                "Ditter processing settings",
                f"timestamp: {timestamp:%Y-%m-%d %H:%M:%S}",
                f"input image path: {INPUT_PATH}",
                f"project path: {PROJECT_PATH}",
                f"floyd error strength: {floyd_error_strength}",
                f"bayer strength: {bayer_strength}",
                f"mask blur radius: {mask_blur_radius}",
                f"brightness: {brightness}",
                f"contrast: {contrast}",
                f"gamma: {gamma}",
                f"saturation: {saturation}",
                f"palette name: {palette_name}",
                f"palette size: {palette_size}",
                f"palette type: {palette_kind}",
                "palette rgb values:",
                *(f"  {index + 1}: {color}" for index, color in enumerate(palette)),
                f"final output mode: {final_output_mode}",
                f"legacy override mask path: {MASK_PATH}",
                f"mask saved from gui painter: {mask_saved_from_gui_painter}",
                f"mask painter brush size: {mask_painter_brush_size}",
                f"mask painter brush opacity: {mask_painter_brush_opacity}",
                f"mask overlay visible: {mask_overlay_visible}",
                f"layer count: {len(project['layers'])}",
                "layer order:",
                *(
                    f"  {index + 1}: {layer['name']} ({layer['id']})"
                    for index, layer in enumerate(project["layers"])
                ),
                "layers:",
                *(
                    "\n".join(
                        (
                            f"  id: {layer['id']}",
                            f"  name: {layer['name']}",
                            f"  type: {layer.get('type', 'algorithm')}",
                            f"  algorithm: {layer['algorithm']}",
                            f"  locked: {layer.get('locked', False)}",
                            f"  visible: {layer.get('visible', True)}",
                            f"  opacity: {layer.get('opacity', 1.0)}",
                            f"  mask path: {layer.get('mask_path')}",
                            f"  overlay color: {tuple(layer['overlay_color'])}",
                        )
                    )
                    for layer in project["layers"]
                ),
                f"run output folder: {run_output_dir}",
                f"latest output folder: {LATEST_OUTPUT_DIR}",
            )
        )
        + "\n",
        encoding="utf-8",
    )

    report_progress(95, "Updating latest output")
    for filename in OUTPUT_FILENAMES:
        shutil.copy2(run_output_dir / filename, LATEST_OUTPUT_DIR / filename)
    latest_layers_dir = LATEST_OUTPUT_DIR / "layers"
    if latest_layers_dir.exists():
        shutil.rmtree(latest_layers_dir)
    shutil.copytree(run_layers_dir, latest_layers_dir)
    shutil.copy2(settings_path, LATEST_OUTPUT_DIR / "settings.txt")

    for filename in (
        preprocessed_path,
        final_soft_path,
        final_quantized_path,
    ):
        print_unique_colors(filename)

    print(f"Latest output directory: {LATEST_OUTPUT_DIR}")
    print(f"Run output directory: {run_output_dir}")
    print("Generated files:")
    for filename in (*OUTPUT_FILENAMES, "settings.txt"):
        print(f"  {run_output_dir / filename}")

    report_progress(100, "Done")
    return {
        "run_dir": run_output_dir,
        "latest_dir": LATEST_OUTPUT_DIR,
        "output_path": LATEST_OUTPUT_DIR / "output.png",
    }


def main() -> None:
    process_images()


if __name__ == "__main__":
    main()
