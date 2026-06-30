"""Layer project model for algorithm-mask compositing."""

from __future__ import annotations

from dataclasses import asdict, dataclass, field
import json
from pathlib import Path
from uuid import uuid4

from PIL import Image, ImageOps

PROJECT_PATH = Path("project.json")
LAYER_MASK_DIR = Path("masks") / "layers"


@dataclass
class AlgorithmLayer:
    id: str
    name: str
    type: str
    algorithm: str
    visible: bool
    opacity: float
    mask_path: str | None
    overlay_color: tuple[int, int, int]
    locked: bool = False
    settings: dict = field(default_factory=dict)


def _new_layer_id() -> str:
    return uuid4().hex[:12]


def ensure_layer_mask_dir() -> None:
    LAYER_MASK_DIR.mkdir(parents=True, exist_ok=True)


def _layer_to_dict(layer: AlgorithmLayer) -> dict:
    data = asdict(layer)
    data["overlay_color"] = list(layer.overlay_color)
    return data


def _dict_to_layer(data: dict) -> AlgorithmLayer:
    return AlgorithmLayer(
        id=str(data["id"]),
        name=str(data["name"]),
        type=str(data.get("type", "algorithm")),
        algorithm=str(data["algorithm"]),
        visible=bool(data.get("visible", True)),
        opacity=float(data.get("opacity", 1.0)),
        mask_path=str(data.get("mask_path") or ""),
        overlay_color=tuple(data.get("overlay_color", (0, 220, 255))),
        locked=bool(data.get("locked", False)),
        settings=dict(data.get("settings", {})),
    )


def create_base_layer() -> dict:
    return {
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
    }


def create_layer(
    name: str,
    algorithm: str,
    image_size: tuple[int, int],
    mask_fill: int = 0,
    overlay_color: tuple[int, int, int] = (0, 220, 255),
) -> AlgorithmLayer:
    ensure_layer_mask_dir()
    layer_id = _new_layer_id()
    mask_path = LAYER_MASK_DIR / f"{layer_id}_mask.png"
    Image.new("L", image_size, mask_fill).save(mask_path)
    return AlgorithmLayer(
        id=layer_id,
        name=name,
        type="algorithm",
        algorithm=algorithm,
        visible=True,
        opacity=1.0,
        mask_path=str(mask_path),
        overlay_color=overlay_color,
        locked=False,
    )


def create_default_layer_project(
    input_image_path: str | Path,
    base_algorithm: str,
    override_algorithm: str,
    override_mask_path: str | Path,
) -> dict:
    input_path = Path(input_image_path)
    with Image.open(input_path) as image:
        image_size = image.size

    algorithm = create_layer(
        "Bayer Layer",
        base_algorithm if base_algorithm in {"bayer", "floyd"} else "bayer",
        image_size,
        mask_fill=0,
        overlay_color=(0, 255, 255),
    )

    old_mask_path = Path(override_mask_path)
    if old_mask_path.is_file():
        with Image.open(old_mask_path) as old_mask:
            mask = old_mask.convert("L").resize(image_size, Image.Resampling.LANCZOS)
            mask.save(algorithm.mask_path)

    return {
        "version": "1.2.5",
        "input_path": str(input_path),
        "layers": [create_base_layer(), _layer_to_dict(algorithm)],
        "global_settings": {},
    }


def load_layer_project(path: str | Path = PROJECT_PATH) -> dict:
    project_path = Path(path)
    data = json.loads(project_path.read_text(encoding="utf-8"))
    data["layers"] = [_layer_to_dict(_dict_to_layer(layer)) for layer in data["layers"]]
    return migrate_layer_project(data)


def migrate_layer_project(project: dict) -> dict:
    layers = project.get("layers", [])
    if not layers:
        project["layers"] = [create_base_layer()]
        project["version"] = "1.2.5"
        return project

    migrated_layers: list[dict] = []
    has_base = False
    for index, layer in enumerate(layers):
        layer_type = layer.get("type")
        looks_like_old_base = (
            not has_base
            and layer.get("id") != "base"
            and str(layer.get("name", "")).lower() in {"base", "base image"}
        )
        if layer_type == "base" or looks_like_old_base:
            base = create_base_layer()
            base["visible"] = True
            migrated_layers.append(base)
            has_base = True
            continue
        migrated_layers.append(
            {
                "id": str(layer["id"]),
                "name": str(layer.get("name", "Algorithm Layer")),
                "type": "algorithm",
                "algorithm": str(layer.get("algorithm", "bayer")),
                "visible": bool(layer.get("visible", True)),
                "opacity": float(layer.get("opacity", 1.0)),
                "mask_path": str(layer.get("mask_path") or ""),
                "overlay_color": list(layer.get("overlay_color", [0, 220, 255])),
                "locked": False,
                "settings": dict(layer.get("settings", {})),
            }
        )

    if not has_base:
        migrated_layers.insert(0, create_base_layer())
    migrated_layers.sort(key=lambda item: 0 if item.get("type") == "base" else 1)
    project["layers"] = migrated_layers
    project["version"] = "1.2.5"
    return project


def save_layer_project(path: str | Path, project: dict) -> None:
    ensure_layer_mask_dir()
    project_path = Path(path)
    project_path.write_text(json.dumps(project, indent=4), encoding="utf-8")


def layer_from_dict(data: dict) -> AlgorithmLayer:
    return _dict_to_layer(data)


def layer_to_dict(layer: AlgorithmLayer) -> dict:
    return _layer_to_dict(layer)


def resize_layer_masks(project: dict, image_size: tuple[int, int]) -> None:
    ensure_layer_mask_dir()
    for layer in project["layers"]:
        if layer.get("type") == "base":
            layer["id"] = "base"
            layer["name"] = "Base Image"
            layer["algorithm"] = "none"
            layer["visible"] = True
            layer["opacity"] = 1.0
            layer["mask_path"] = None
            layer["locked"] = True
            continue
        mask_path = Path(layer["mask_path"])
        if mask_path.is_file():
            with Image.open(mask_path) as mask:
                resized = mask.convert("L").resize(image_size, Image.Resampling.LANCZOS)
        else:
            fill = 255 if layer["name"].lower() == "base" else 0
            resized = Image.new("L", image_size, fill)
        mask_path.parent.mkdir(parents=True, exist_ok=True)
        resized.save(mask_path)


def _project_from_args(project_or_layer_id, layer_id):
    if layer_id is None:
        project = load_layer_project(PROJECT_PATH)
        return project, project_or_layer_id, True
    return project_or_layer_id, layer_id, False


def duplicate_layer(project_or_layer_id, layer_id: str | None = None) -> dict | None:
    project, layer_id, should_save = _project_from_args(project_or_layer_id, layer_id)
    for index, layer in enumerate(project["layers"]):
        if layer["id"] == layer_id:
            if layer.get("type") == "base" or layer.get("locked", False):
                return None
            with Image.open(layer["mask_path"]) as mask:
                duplicate = create_layer(
                    f"{layer['name']} Copy",
                    layer["algorithm"],
                    mask.size,
                    overlay_color=tuple(layer["overlay_color"]),
                )
                mask.convert("L").save(duplicate.mask_path)
            data = _layer_to_dict(duplicate)
            data["visible"] = layer.get("visible", True)
            data["opacity"] = layer.get("opacity", 1.0)
            data["type"] = "algorithm"
            data["locked"] = False
            project["layers"].insert(index + 1, data)
            if should_save:
                save_layer_project(PROJECT_PATH, project)
            return data
    return None


def delete_layer(project_or_layer_id, layer_id: str | None = None) -> None:
    project, layer_id, should_save = _project_from_args(project_or_layer_id, layer_id)
    project["layers"] = [
        layer
        for layer in project["layers"]
        if layer["id"] != layer_id
        or layer.get("type") == "base"
        or layer.get("locked", False)
    ]
    if should_save:
        save_layer_project(PROJECT_PATH, project)


def move_layer_up(project_or_layer_id, layer_id: str | None = None) -> None:
    project, layer_id, should_save = _project_from_args(project_or_layer_id, layer_id)
    layers = project["layers"]
    for index, layer in enumerate(layers[:-1]):
        if layer["id"] == layer_id:
            if layer.get("type") == "base" or layer.get("locked", False):
                return
            layers[index], layers[index + 1] = layers[index + 1], layers[index]
            layers.sort(key=lambda item: 0 if item.get("type") == "base" else 1)
            if should_save:
                save_layer_project(PROJECT_PATH, project)
            return


def move_layer_down(project_or_layer_id, layer_id: str | None = None) -> None:
    project, layer_id, should_save = _project_from_args(project_or_layer_id, layer_id)
    layers = project["layers"]
    for index, layer in enumerate(layers[1:], start=1):
        if layer["id"] == layer_id:
            if layer.get("type") == "base" or layer.get("locked", False):
                return
            layers[index], layers[index - 1] = layers[index - 1], layers[index]
            layers.sort(key=lambda item: 0 if item.get("type") == "base" else 1)
            if should_save:
                save_layer_project(PROJECT_PATH, project)
            return


def invert_layer_mask(layer: dict) -> None:
    if layer.get("type") == "base" or not layer.get("mask_path"):
        return
    with Image.open(layer["mask_path"]) as mask:
        ImageOps.invert(mask.convert("L")).save(layer["mask_path"])
