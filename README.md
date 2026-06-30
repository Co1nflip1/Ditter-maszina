# Ditter v1.2.5

Ditter applies palette-dithering algorithms through a simple layer system. Each
layer renders one algorithm result and has its own grayscale mask. Black hides a
layer, white shows it, and gray partially blends it with lower layers.

## Setup

Install Python 3.9+ and the dependencies:

```powershell
python -m pip install -r requirements.txt
```

The source image is `inputs/input.jpg`, but the GUI can start without it. Layer
masks are saved under `masks/layers/`, and the layer project is saved as
`project.json`.

## Output history

Every processing operation creates a separate timestamped directory:

```text
outputs/runs/run_YYYY-MM-DD_HH-MM-SS/
```

Each run contains the preprocessed input, layer composite, quantized result,
selected main output, palette preview, effective mask, per-layer debug outputs,
and `settings.txt`. The settings file records the timestamp, source paths,
preprocessing values, processing parameters, palette values, layer order, layer
algorithms, visibility, opacity, mask paths, overlay colors, run directory, and
selected final output mode. Compare older results by opening adjacent folders
under `outputs/runs/` and reviewing their images and settings files.

The newest images and `settings.txt` are also copied to `outputs/latest/`.
The GUI no longer shows `outputs/latest/output.png` automatically on startup;
the processed preview updates after **Run Processing**, or after clicking
**Load Latest Output**. Updating `latest` never removes or overwrites a
historical run.

## Command-line mode

Run with default algorithms and parameters:

```powershell
python main.py
```

## GUI mode

Start the maximized dark GUI with:

```powershell
python gui.py
```

The GUI opens maximized. It can open safely with no input image loaded. In that
state, the input preview shows **No input image loaded. Click Load Image.**,
the output preview shows **No output yet. Click Run Processing.**, layer controls
are disabled, and **Run Processing** is disabled until an image is loaded.

The main area shows the input and processed output previews side by side, while
the lower tool panel now uses tabs instead of a crowded row of controls. This
keeps the canvases large and prevents file, layer, mask painting, and processing
buttons from being compressed into clipped labels.

The tool panel is organized into:

- **File** for loading images and masks, showing the mask preview, opening the
  output history, and loading the latest output.
- **Layers** for the layer table, layer ordering, layer duplication, algorithm
  selection, opacity, overlay color, and active-layer mask actions.
- **Mask Painting** for enabling painting, toggling the overlay, brush settings,
  paint/erase mode, and mask save/reload actions.
- **Processing** for algorithm defaults, final output mode, dithering strength,
  mask blur, and **Run Processing**.
- **Preprocessing** for brightness, contrast, gamma, and saturation.
- **Palette** for palette preset, palette size, and the custom palette editor.
- **Settings History** for manual snapshots, restoring older settings,
  deleting selected entries, clearing history, and refreshing the history table.

On startup, the input preview may show `inputs/input.jpg` if it exists. The
processed output preview always starts empty with a prompt instead of showing an
older saved output. Click **Load Image** to copy an image to `inputs/input.jpg`
and create or update the layer project for that image size. Click **Run
Processing** to generate and display the current result, or click **Load
Latest Output** to explicitly load the last saved `outputs/latest/output.png`.

If you replace an already loaded image, the GUI asks whether to save the current
active layer mask, discard changes, or cancel. **Run Processing** requires an
input image and will show an error if no image is loaded.

Image processing runs in a background thread when **Run Processing** is clicked,
so the window should remain responsive while a run is active. **Run Processing**
is disabled during processing to prevent duplicate simultaneous runs, and the
processed output preview updates after processing finishes.

The bottom of the GUI shows a processing progress bar and stage message while a
run is active. Progress is approximate, because different algorithms and layer
counts take different amounts of time, but it reports the main stages: loading,
preprocessing, generating layer outputs, compositing, final quantization, saving
history, and updating `outputs/latest/`. The bar reaches 100% when processing is
done, and the status line reports that the output preview was updated.

The **Processing** tab also includes **Reset Settings to Defaults**. Reset asks
for confirmation, then restores processing parameters, preprocessing values,
palette preset and size, final output mode, brush size, brush opacity, mask
overlay visibility, mask-painting enabled state, and layer algorithm/opacity
settings to their defaults. It does not delete the loaded input image, masks,
layers, custom palettes, or anything under `outputs/runs/`.

## Settings history

Ditter stores GUI settings snapshots in:

```text
settings_history/settings_history.json
```

This settings history is separate from output history. Output run folders and
their `settings.txt` files are still created under `outputs/runs/`, and clearing
settings history does not delete images, masks, custom palettes, or output
files.

The **Settings History** tab shows previous snapshots with time, reason,
palette, palette size, final output mode, preprocessing values, layer count, and
the associated output run directory when one exists.

- **Save Snapshot** stores the current GUI settings with the reason
  `Manual Snapshot`.
- **Restore Selected** asks for confirmation, applies the selected settings to
  the GUI controls, restores layer metadata when available, and does not
  automatically run processing. Click **Run Processing** afterward to generate a
  result with restored settings.
- **Delete Selected** removes only the selected settings history entry. It does
  not delete output files.
- **Clear History** removes all settings history entries after confirmation. It
  does not delete output history.
- Successful **Run Processing** saves a settings history entry with the reason
  `Run Processing` and the new output run folder.

Both previews support detail inspection:

- **Fit** scales the image to the preview panel while preserving aspect ratio.
- **100%** resets the image to pixel-size view.
- **Zoom In** and **Zoom Out** adjust magnification.
- The mouse wheel zooms when the cursor is over a preview.
- Drag inside a zoomed preview to pan around the image.

## Layers

The layer system uses a graphics-editor-style neutral base plus effect layers.
If `project.json` is missing, Ditter creates a default two-layer project:

- **Base Image** is locked, always visible, uses no algorithm, and renders the
  preprocessed source image directly.
- **Bayer Layer** is an algorithm layer above the base. It starts with a black
  mask, so the initial result looks like the clean Base Image until you paint
  the layer mask.

Layers are composited in order using simple Normal compositing. The Base Image
is the clean starting image. Each visible algorithm layer renders its selected
algorithm over the full preprocessed image, then its mask and opacity control
how much of that algorithm result is composited over the current image.

The **Layers** tab lets you add, delete, duplicate, move, and rename layers.
Select a row to make it the active layer. The active layer controls let you pick
its algorithm, set opacity from `0.0` to `1.0`, choose its overlay color, and
clear, invert, save, or reload that layer's mask.

The Base Image layer is locked. It cannot be deleted, renamed, assigned an
algorithm, painted, or edited with mask controls. Select or add an algorithm
layer to paint a mask. New algorithm layers use Bayer by default and start with
black masks, so painting white or gray into the mask reveals the algorithm only
where you choose.

Layer masks are stored as:

```text
masks/layers/<layer_id>_mask.png
```

Per-layer debug output is saved in each run and in `outputs/latest/`:

```text
layers/<layer_id>_output.png
layers/<layer_id>_mask.png
```

## Mask painting

Enable **Mask Painting** to paint directly over the input preview while an
algorithm layer is selected. Painting does not change the input image or the
Base Image layer; it edits the active algorithm layer's grayscale mask in
memory. The mask appears as a semi-transparent colored overlay using the active
layer's overlay color, so painted areas do not look like black marks on the
source image.

- **Paint Layer Mask** increases active-layer mask values toward white.
- **Erase Layer Mask** decreases active-layer mask values toward black.
- **Brush Size** controls the circular brush size.
- **Brush Opacity** controls how strongly each stroke changes the mask.
- **Show Mask Overlay** toggles the active-layer overlay without changing the
  mask.
- **Save Active Layer Mask** writes the current mask to the active layer's mask
  file.
- **Reload Active Layer Mask** reloads the active layer's mask file.
- **Clear Mask** sets the whole mask to black.
- **Invert Mask** swaps hidden and visible areas for the active layer.

When **Run Processing** is clicked, the GUI automatically saves the current
active layer mask and `project.json` before starting background processing. Each
run and `outputs/latest/` include `used_mask.png`, a combined visibility mask
kept for quick inspection.

## Preprocessing

Preprocessing happens before any algorithm layers run. The Base Image and all
algorithm layers use the same preprocessed image; separate preprocessing per
algorithm layer is not implemented yet. Parameter changes affect the image only
after clicking **Run Processing**.

- **Brightness** uses `1.00` for unchanged input, `0.00` for black, and values
  above `1.00` to brighten the image.
- **Contrast** uses `1.00` for unchanged input, `0.00` for low contrast, and
  values above `1.00` to increase contrast.
- **Gamma** uses `1.00` for unchanged midtones. Lower and higher values shift
  midtone brightness before dithering.
- **Saturation** uses `1.00` for unchanged input, `0.00` for grayscale, and
  values above `1.00` to increase color intensity.

## Processing parameters

Processing parameter changes affect the image only after clicking
**Run Processing**.

- **Floyd Error Strength** controls how strongly Floyd-Steinberg error diffusion
  pushes quantization error into neighboring pixels. Lower values reduce the
  diffusion effect; higher values make it more pronounced. The default is `0.60`.
- **Bayer Strength** controls the strength of the ordered 8x8 Bayer pattern.
  Lower values make the ordered pattern subtler; higher values make it stronger.
  The default is `18.0`.
- **Mask Blur Radius** controls how much the override mask is softened before
  blending the base and override results. `0.0` keeps the mask edge hard, while
  higher values create wider blended transitions. The default is `8.0`.

## Palette

Palette changes affect the image only after clicking **Run Processing**.

- **Palette Preset** selects the named color palette used by algorithm layers
  and final quantized output.
- **Palette Size** selects how many colors from the preset are used. Supported
  sizes are `2`, `4`, `8`, `12`, and `16`.

Available presets:

- `night_sunset`: the original default night/sunset palette.
- `grayscale`: black-to-white grayscale.
- `blue_magenta`: dark navy, blue, cyan, purple, magenta, and pink.
- `green_monochrome`: black through dark, mid, and light green.
- `warm_retro`: dark brown, red, orange, yellow, and cream.

Custom palettes are saved as JSON files in `palettes/custom/`. The GUI shows
them in the **Palette Preset** dropdown as `custom/name`.

Custom palette JSON format:

```json
{
    "name": "my_palette",
    "colors": [
        [12, 20, 36],
        [40, 80, 160],
        [220, 40, 180]
    ]
}
```

Click **Edit Custom Palettes** in the **Palette** tab to open the visual custom
palette editor. Choose the current color with the color wheel and brightness
slider, or enter exact values in the RGB and HEX fields. **Apply / Add Color**
appends the current color as the next palette color. Custom palettes are a
user-defined list of arbitrary colors; they do not need to be smooth gradients
and the editor does not interpolate between selected colors.

Selected colors are shown as numbered swatches. Clicking a swatch loads that
color into **Current Color** so it can be adjusted and written back with
**Update Selected Color**. The editor can also remove colors, move them left or
right, clear the palette, create a new palette, duplicate, delete, and save
palettes. Custom palettes must have a file-safe name using letters, numbers,
underscore, or dash, and must contain 2 to 32 RGB colors.

After saving a custom palette, it appears in **Palette Preset** as
`custom/name`. Palette changes apply only after clicking **Run Processing**.

Every run saves `palette_preview.png`, a horizontal strip of the selected
palette colors. It is saved both in the timestamped run folder and in
`outputs/latest/`.

**Final Output Mode** controls which final image becomes `output.png`:

- **Soft blend** saves the blended result as `final_soft.png` and makes
  `output.png` an exact copy of it.
- **Quantized palette** saves the palette-quantized result as
  `final_quantized.png` and makes `output.png` an exact copy of it.

Both `final_soft.png` and `final_quantized.png` are always saved in
`outputs/latest/` and in each timestamped run folder, regardless of the selected
mode. `preprocessed.png`, `palette_preview.png`, `used_mask.png`, and per-layer
debug files are also saved. `settings.txt` stores the selected final output
mode, preprocessing values, palette values, processing parameter values, and
layer information. Each click creates a new run folder and refreshes the
processed preview from `outputs/latest/output.png`. **Open Outputs Folder**
opens the run history when it exists.

Real-time preview and multi-algorithm painting are planned for later versions.
