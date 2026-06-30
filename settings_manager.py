"""Settings defaults and JSON history for the Ditter GUI."""

from __future__ import annotations

from copy import deepcopy
from datetime import datetime
import json
from pathlib import Path

SETTINGS_HISTORY_DIR = Path("settings_history")
SETTINGS_HISTORY_PATH = SETTINGS_HISTORY_DIR / "settings_history.json"
SETTINGS_HISTORY_VERSION = "1.0"

DEFAULT_SETTINGS = {
    "base_algorithm": "bayer",
    "override_algorithm": "floyd",
    "final_output_mode": "soft",
    "floyd_error_strength": 0.6,
    "bayer_strength": 18.0,
    "mask_blur_radius": 8.0,
    "brightness": 1.0,
    "contrast": 1.0,
    "gamma": 1.0,
    "saturation": 1.0,
    "palette_name": "night_sunset",
    "palette_size": 16,
    "brush_size": 40,
    "brush_opacity": 1.0,
    "mask_overlay_visible": True,
    "mask_painting_enabled": False,
    "default_layer_algorithm": "bayer",
    "default_layer_opacity": 1.0,
}


def get_default_settings() -> dict:
    return deepcopy(DEFAULT_SETTINGS)


def collect_current_settings(gui) -> dict:
    settings = get_default_settings()
    settings.update(
        {
            "final_output_mode": gui.final_output_mode_combo.currentData(),
            "base_algorithm": gui.base_algorithm_combo.currentText(),
            "override_algorithm": gui.override_algorithm_combo.currentText(),
            "floyd_error_strength": gui.floyd_strength_control.value(),
            "bayer_strength": gui.bayer_strength_control.value(),
            "mask_blur_radius": gui.mask_blur_control.value(),
            "brightness": gui.brightness_control.value(),
            "contrast": gui.contrast_control.value(),
            "gamma": gui.gamma_control.value(),
            "saturation": gui.saturation_control.value(),
            "palette_name": gui.palette_name_combo.currentText(),
            "palette_size": gui.palette_size_combo.currentData(),
            "brush_size": gui.brush_size_control.value(),
            "brush_opacity": gui.brush_opacity_control.value(),
            "mask_overlay_visible": gui.show_mask_overlay_check.isChecked(),
            "mask_painting_enabled": gui.enable_mask_painting_check.isChecked(),
            "layers": _collect_layer_settings(gui),
        }
    )
    return settings


def apply_settings_to_gui(gui, settings: dict) -> None:
    defaults = get_default_settings()
    values = {**defaults, **settings}
    _set_combo_by_text(gui.base_algorithm_combo, values["base_algorithm"])
    _set_combo_by_text(gui.override_algorithm_combo, values["override_algorithm"])
    _set_combo_by_data(gui.final_output_mode_combo, values["final_output_mode"])
    _set_combo_by_text(gui.palette_name_combo, values["palette_name"])
    _set_combo_by_data(gui.palette_size_combo, values["palette_size"])
    gui.floyd_strength_control.setValue(float(values["floyd_error_strength"]))
    gui.bayer_strength_control.setValue(float(values["bayer_strength"]))
    gui.mask_blur_control.setValue(float(values["mask_blur_radius"]))
    gui.brightness_control.setValue(float(values["brightness"]))
    gui.contrast_control.setValue(float(values["contrast"]))
    gui.gamma_control.setValue(float(values["gamma"]))
    gui.saturation_control.setValue(float(values["saturation"]))
    gui.brush_size_control.setValue(int(values["brush_size"]))
    gui.brush_opacity_control.setValue(float(values["brush_opacity"]))
    gui.show_mask_overlay_check.setChecked(bool(values["mask_overlay_visible"]))
    gui.enable_mask_painting_check.setChecked(bool(values["mask_painting_enabled"]))

    layers = values.get("layers") or []
    if gui.layer_project is not None and layers:
        gui.layer_project["layers"] = [_clean_layer(layer) for layer in layers]
        if not any(layer.get("type") == "base" for layer in gui.layer_project["layers"]):
            gui.layer_project["layers"].insert(
                0,
                {
                    "id": "base",
                    "name": "Base Image",
                    "type": "base",
                    "algorithm": "none",
                    "visible": True,
                    "opacity": 1.0,
                    "mask_path": None,
                    "overlay_color": [80, 180, 255],
                    "locked": True,
                    "settings": {},
                },
            )
        gui.layer_project["layers"].sort(
            key=lambda layer: 0 if layer.get("type") == "base" else 1
        )
        if gui.layer_project["layers"]:
            gui.active_layer_id = gui.layer_project["layers"][-1]["id"]
        gui.save_layer_project_state()
        gui.refresh_layers_table()


def reset_gui_to_defaults(gui) -> None:
    defaults = get_default_settings()
    apply_settings_to_gui(gui, defaults)
    if gui.layer_project is not None:
        for layer in gui.layer_project["layers"]:
            if layer.get("type") == "base":
                layer["id"] = "base"
                layer["name"] = "Base Image"
                layer["algorithm"] = "none"
                layer["visible"] = True
                layer["opacity"] = 1.0
                layer["mask_path"] = None
                layer["locked"] = True
            else:
                layer["algorithm"] = defaults["default_layer_algorithm"]
                layer["opacity"] = defaults["default_layer_opacity"]
                layer["type"] = "algorithm"
                layer["locked"] = False
        gui.save_layer_project_state()
        gui.refresh_layers_table()


def save_settings_history_entry(
    settings: dict,
    reason: str,
    output_run_dir: str | None = None,
) -> None:
    history = _load_history_document()
    timestamp = datetime.now()
    entry = {
        "id": _unique_entry_id(history, timestamp),
        "timestamp": timestamp.strftime("%Y-%m-%d %H:%M:%S"),
        "reason": reason,
        "output_run_dir": output_run_dir,
        "settings": deepcopy(settings),
    }
    history["entries"].append(entry)
    _save_history_document(history)


def load_settings_history() -> list[dict]:
    return _load_history_document()["entries"]


def restore_settings_history_entry(gui, entry_id: str) -> None:
    for entry in load_settings_history():
        if entry["id"] == entry_id:
            apply_settings_to_gui(gui, entry.get("settings", {}))
            return
    raise ValueError(f"Settings history entry not found: {entry_id}")


def delete_settings_history_entry(entry_id: str) -> None:
    history = _load_history_document()
    history["entries"] = [
        entry for entry in history["entries"] if entry.get("id") != entry_id
    ]
    _save_history_document(history)


def clear_settings_history() -> None:
    _save_history_document({"version": SETTINGS_HISTORY_VERSION, "entries": []})


def _collect_layer_settings(gui) -> list[dict]:
    if gui.layer_project is None:
        return []
    return [_clean_layer(layer) for layer in gui.layer_project.get("layers", [])]


def _clean_layer(layer: dict) -> dict:
    layer_type = str(layer.get("type", "algorithm"))
    is_base = (
        layer_type == "base"
        or str(layer.get("id")) == "base"
        or str(layer.get("name", "")).lower() in {"base", "base image"}
    )
    return {
        "id": "base" if is_base else str(layer["id"]),
        "name": "Base Image" if is_base else str(layer["name"]),
        "type": "base" if is_base else "algorithm",
        "algorithm": "none" if is_base else str(layer.get("algorithm", "bayer")),
        "visible": True if is_base else bool(layer.get("visible", True)),
        "opacity": 1.0 if is_base else float(layer.get("opacity", 1.0)),
        "mask_path": None if is_base else str(layer.get("mask_path") or ""),
        "overlay_color": list(layer.get("overlay_color", [0, 220, 255])),
        "locked": True if is_base else bool(layer.get("locked", False)),
        "settings": dict(layer.get("settings", {})),
    }


def _set_combo_by_data(combo, value) -> None:
    index = combo.findData(value)
    if index >= 0:
        combo.setCurrentIndex(index)


def _set_combo_by_text(combo, text: str) -> None:
    index = combo.findText(str(text))
    if index >= 0:
        combo.setCurrentIndex(index)


def _load_history_document() -> dict:
    SETTINGS_HISTORY_DIR.mkdir(parents=True, exist_ok=True)
    if not SETTINGS_HISTORY_PATH.is_file():
        history = {"version": SETTINGS_HISTORY_VERSION, "entries": []}
        _save_history_document(history)
        return history
    try:
        history = json.loads(SETTINGS_HISTORY_PATH.read_text(encoding="utf-8"))
    except json.JSONDecodeError:
        history = {"version": SETTINGS_HISTORY_VERSION, "entries": []}
    history.setdefault("version", SETTINGS_HISTORY_VERSION)
    history.setdefault("entries", [])
    return history


def _save_history_document(history: dict) -> None:
    SETTINGS_HISTORY_DIR.mkdir(parents=True, exist_ok=True)
    SETTINGS_HISTORY_PATH.write_text(
        json.dumps(history, indent=4),
        encoding="utf-8",
    )


def _unique_entry_id(history: dict, timestamp: datetime) -> str:
    base_id = timestamp.strftime("settings_%Y-%m-%d_%H-%M-%S")
    existing_ids = {entry.get("id") for entry in history.get("entries", [])}
    if base_id not in existing_ids:
        return base_id
    suffix = 1
    while f"{base_id}_{suffix:02d}" in existing_ids:
        suffix += 1
    return f"{base_id}_{suffix:02d}"
