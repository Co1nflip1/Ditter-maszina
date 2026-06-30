"""Zoomable image preview widget for the PySide6 GUI."""

from __future__ import annotations

from pathlib import Path

from PIL import Image, ImageChops, ImageDraw, ImageOps

from PySide6.QtCore import Qt
from PySide6.QtGui import QImage, QMouseEvent, QPainter, QPixmap, QWheelEvent
from PySide6.QtWidgets import (
    QGraphicsPixmapItem,
    QGraphicsScene,
    QGraphicsTextItem,
    QGraphicsView,
)


class ZoomableImageView(QGraphicsView):
    """A reusable image viewer with fit, zoom, reset, wheel zoom, and panning."""

    def __init__(self, placeholder: str = "") -> None:
        super().__init__()
        self._scene = QGraphicsScene(self)
        self._pixmap_item: QGraphicsPixmapItem | None = None
        self._placeholder_item: QGraphicsTextItem | None = None
        self._placeholder = placeholder
        self._fit_on_resize = False
        self._zoom_factor = 1.0

        self.setScene(self._scene)
        self.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.setDragMode(QGraphicsView.DragMode.ScrollHandDrag)
        self.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform, False)
        self.setTransformationAnchor(QGraphicsView.ViewportAnchor.AnchorUnderMouse)
        self.setResizeAnchor(QGraphicsView.ViewportAnchor.AnchorViewCenter)
        self.setMinimumSize(360, 260)
        self.setStyleSheet("border: 1px solid #777; background: #202020; color: #bbb;")
        self.clear()

    def set_image(self, path: str | Path) -> None:
        """Load an image from disk and fit it into the view."""
        pixmap = QPixmap(str(path))
        if pixmap.isNull():
            raise ValueError(f"Could not display image: {path}")

        self._scene.clear()
        self._placeholder_item = None
        self._pixmap_item = self._scene.addPixmap(pixmap)
        self._scene.setSceneRect(self._pixmap_item.boundingRect())
        self.fit_to_view()

    def clear(self) -> None:
        """Clear the image and show the placeholder text, if provided."""
        self._scene.clear()
        self._pixmap_item = None
        self._zoom_factor = 1.0
        self.resetTransform()
        if self._placeholder:
            self._placeholder_item = self._scene.addText(self._placeholder)
            self._placeholder_item.setDefaultTextColor(Qt.GlobalColor.lightGray)
            bounds = self._placeholder_item.boundingRect()
            self._placeholder_item.setPos(-bounds.width() / 2, -bounds.height() / 2)
            self._scene.setSceneRect(-180, -130, 360, 260)
        else:
            self._placeholder_item = None
            self._scene.setSceneRect(0, 0, 360, 260)

    def fit_to_view(self) -> None:
        """Fit the image to the viewport while preserving aspect ratio."""
        if self._pixmap_item is None:
            return
        self._fit_on_resize = True
        self.resetTransform()
        self.fitInView(
            self._pixmap_item,
            Qt.AspectRatioMode.KeepAspectRatio,
        )
        self._zoom_factor = 1.0

    def zoom_in(self) -> None:
        """Zoom in around the view center."""
        self._apply_zoom(1.25)

    def zoom_out(self) -> None:
        """Zoom out around the view center."""
        self._apply_zoom(0.8)

    def reset_zoom(self) -> None:
        """Show the image at 100% pixel size."""
        if self._pixmap_item is None:
            return
        self._fit_on_resize = False
        self.resetTransform()
        self._zoom_factor = 1.0
        self.centerOn(self._pixmap_item)

    def wheelEvent(self, event: QWheelEvent) -> None:
        if self._pixmap_item is None:
            event.ignore()
            return
        factor = 1.25 if event.angleDelta().y() > 0 else 0.8
        self._apply_zoom(factor)
        event.accept()

    def resizeEvent(self, event) -> None:  # noqa: ANN001 - Qt override signature.
        super().resizeEvent(event)
        if self._fit_on_resize and self._pixmap_item is not None:
            self.fit_to_view()

    def _apply_zoom(self, factor: float) -> None:
        if self._pixmap_item is None:
            return
        next_zoom = self._zoom_factor * factor
        if not 0.05 <= next_zoom <= 40.0:
            return
        self._fit_on_resize = False
        self.scale(factor, factor)
        self._zoom_factor = next_zoom


class MaskPaintImageView(ZoomableImageView):
    """Zoomable image view with a paintable grayscale override-mask overlay."""

    def __init__(self, placeholder: str = "") -> None:
        self._overlay_item: QGraphicsPixmapItem | None = None
        self._mask = Image.new("L", (1, 1), 0)
        self._overlay_bytes: bytes | None = None
        self.painting_enabled = False
        self.overlay_visible = True
        self.paint_mode = "paint"
        self.brush_size = 40
        self.brush_opacity = 1.0
        self.overlay_color = (0, 220, 255)
        self._painting = False
        super().__init__(placeholder)

    def set_image(self, path: str | Path) -> None:
        super().set_image(path)
        if self._pixmap_item is None:
            return
        size = self.image_size()
        self._mask = Image.new("L", size, 0)
        self._overlay_item = self._scene.addPixmap(QPixmap())
        self._overlay_item.setZValue(1)
        self._overlay_item.setVisible(self.overlay_visible)
        self.update_overlay()

    def clear(self) -> None:
        super().clear()
        self._overlay_item = None
        self._mask = Image.new("L", (1, 1), 0)
        self._overlay_bytes = None

    def image_size(self) -> tuple[int, int]:
        if self._pixmap_item is None:
            return (1, 1)
        pixmap = self._pixmap_item.pixmap()
        return (pixmap.width(), pixmap.height())

    def load_mask(self, path: str | Path) -> None:
        if self._pixmap_item is None:
            return
        mask_path = Path(path)
        image_size = self.image_size()
        if mask_path.is_file():
            with Image.open(mask_path) as mask:
                self._mask = mask.convert("L").resize(
                    image_size,
                    Image.Resampling.LANCZOS,
                )
        else:
            self._mask = Image.new("L", image_size, 0)
        self.update_overlay()

    def save_mask(self, path: str | Path) -> None:
        if self._pixmap_item is None:
            return
        mask_path = Path(path)
        mask_path.parent.mkdir(parents=True, exist_ok=True)
        self._mask.save(mask_path)

    def clear_mask(self) -> None:
        if self._pixmap_item is None:
            return
        self._mask = Image.new("L", self.image_size(), 0)
        self.update_overlay()

    def invert_mask(self) -> None:
        if self._pixmap_item is None:
            return
        self._mask = ImageOps.invert(self._mask)
        self.update_overlay()

    def set_painting_enabled(self, enabled: bool) -> None:
        self.painting_enabled = enabled
        self.setDragMode(
            QGraphicsView.DragMode.NoDrag
            if enabled
            else QGraphicsView.DragMode.ScrollHandDrag
        )

    def set_overlay_visible(self, visible: bool) -> None:
        self.overlay_visible = visible
        if self._overlay_item is not None:
            self._overlay_item.setVisible(visible)

    def update_overlay(self) -> None:
        if self._overlay_item is None or self._pixmap_item is None:
            return
        alpha = self._mask.point(lambda value: int(value * 0.3))
        red = Image.new("L", self._mask.size, self.overlay_color[0])
        green = Image.new("L", self._mask.size, self.overlay_color[1])
        blue = Image.new("L", self._mask.size, self.overlay_color[2])
        overlay = Image.merge("RGBA", (red, green, blue, alpha))
        self._overlay_bytes = overlay.tobytes("raw", "RGBA")
        qimage = QImage(
            self._overlay_bytes,
            overlay.width,
            overlay.height,
            overlay.width * 4,
            QImage.Format.Format_RGBA8888,
        )
        self._overlay_item.setPixmap(QPixmap.fromImage(qimage))
        self._overlay_item.setVisible(self.overlay_visible)

    def mousePressEvent(self, event: QMouseEvent) -> None:
        if self._should_paint(event):
            self._painting = True
            self._paint_at_event(event)
            event.accept()
            return
        super().mousePressEvent(event)

    def mouseMoveEvent(self, event: QMouseEvent) -> None:
        if self._painting:
            self._paint_at_event(event)
            event.accept()
            return
        super().mouseMoveEvent(event)

    def mouseReleaseEvent(self, event: QMouseEvent) -> None:
        if self._painting:
            self._painting = False
            event.accept()
            return
        super().mouseReleaseEvent(event)

    def _should_paint(self, event: QMouseEvent) -> bool:
        return (
            self.painting_enabled
            and self._pixmap_item is not None
            and event.button() == Qt.MouseButton.LeftButton
        )

    def _paint_at_event(self, event: QMouseEvent) -> None:
        if self._pixmap_item is None:
            return
        scene_pos = self.mapToScene(event.position().toPoint())
        item_pos = self._pixmap_item.mapFromScene(scene_pos)
        x = int(item_pos.x())
        y = int(item_pos.y())
        width, height = self.image_size()
        if not 0 <= x < width or not 0 <= y < height:
            return

        radius = max(1, int(self.brush_size / 2))
        strength = int(255 * self.brush_opacity)
        brush = Image.new("L", self._mask.size, 0)
        draw = ImageDraw.Draw(brush)
        draw.ellipse((x - radius, y - radius, x + radius, y + radius), fill=strength)
        if self.paint_mode == "erase":
            self._mask = ImageChops.subtract(self._mask, brush)
        else:
            self._mask = ImageChops.add(self._mask, brush)
        self.update_overlay()
