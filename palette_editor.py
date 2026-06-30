"""Custom palette editor dialog for the Ditter GUI."""

from __future__ import annotations

import math
from typing import Sequence

from PySide6.QtCore import QPoint, QRect, Qt, Signal
from PySide6.QtGui import QColor, QImage, QMouseEvent, QPainter, QPen
from PySide6.QtWidgets import (
    QAbstractSpinBox,
    QComboBox,
    QDialog,
    QFormLayout,
    QGridLayout,
    QGroupBox,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QLineEdit,
    QMessageBox,
    QPushButton,
    QScrollArea,
    QSlider,
    QSpinBox,
    QTableWidget,
    QTableWidgetItem,
    QVBoxLayout,
    QWidget,
)

from palettes import (
    delete_custom_palette,
    load_custom_palettes,
    save_custom_palette,
)


MAX_COLORS = 32


def _contrast_color(red: int, green: int, blue: int) -> QColor:
    brightness = (red * 299 + green * 587 + blue * 114) / 1000
    return QColor(18, 22, 28) if brightness > 150 else QColor(245, 247, 250)


class ColorWheelWidget(QWidget):
    """Hue/saturation disk for selecting the current color."""

    colorChanged = Signal(QColor)

    def __init__(self, parent=None) -> None:  # noqa: ANN001 - Qt parent type.
        super().__init__(parent)
        self.setMinimumSize(220, 220)
        self.setMouseTracking(True)
        self._hue = 0.0
        self._saturation = 0.0
        self._value = 1.0
        self._wheel_image: QImage | None = None
        self._wheel_size = 0

    def set_color(self, color: QColor, emit: bool = False) -> None:
        hue, saturation, value, _alpha = color.getHsvF()
        self._hue = 0.0 if hue < 0 else hue
        self._saturation = max(0.0, min(1.0, saturation))
        self._value = max(0.0, min(1.0, value))
        self.update()
        if emit:
            self.colorChanged.emit(self.current_color())

    def set_value(self, value: int) -> None:
        self._value = max(0.0, min(1.0, value / 255))
        self.update()
        self.colorChanged.emit(self.current_color())

    def current_color(self) -> QColor:
        return QColor.fromHsvF(self._hue, self._saturation, self._value)

    def paintEvent(self, _event) -> None:  # noqa: ANN001 - Qt event type.
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        rect = self._wheel_rect()
        if rect.width() <= 0:
            return
        image = self._color_wheel_image(rect.width())
        painter.drawImage(rect, image)

        center = rect.center()
        radius = rect.width() / 2
        angle = self._hue * math.tau
        marker_radius = self._saturation * radius
        marker = QPoint(
            round(center.x() + math.cos(angle) * marker_radius),
            round(center.y() - math.sin(angle) * marker_radius),
        )
        painter.setPen(QPen(QColor(10, 12, 16), 4))
        painter.drawEllipse(marker, 7, 7)
        painter.setPen(QPen(QColor(255, 255, 255), 2))
        painter.drawEllipse(marker, 7, 7)

    def mousePressEvent(self, event: QMouseEvent) -> None:
        self._set_from_position(event.position().toPoint())

    def mouseMoveEvent(self, event: QMouseEvent) -> None:
        if event.buttons() & Qt.MouseButton.LeftButton:
            self._set_from_position(event.position().toPoint())

    def resizeEvent(self, _event) -> None:  # noqa: ANN001 - Qt event type.
        self._wheel_image = None

    def _wheel_rect(self) -> QRect:
        side = min(self.width(), self.height()) - 8
        left = (self.width() - side) // 2
        top = (self.height() - side) // 2
        return QRect(left, top, side, side)

    def _color_wheel_image(self, size: int) -> QImage:
        if self._wheel_image is not None and self._wheel_size == size:
            return self._wheel_image

        image = QImage(size, size, QImage.Format.Format_ARGB32)
        center = (size - 1) / 2
        radius = size / 2
        for y in range(size):
            for x in range(size):
                dx = x - center
                dy = center - y
                distance = math.sqrt(dx * dx + dy * dy)
                saturation = distance / radius
                if saturation > 1:
                    image.setPixelColor(x, y, QColor(0, 0, 0, 0))
                    continue
                hue = (math.atan2(dy, dx) / math.tau) % 1.0
                image.setPixelColor(x, y, QColor.fromHsvF(hue, saturation, 1.0))
        self._wheel_image = image
        self._wheel_size = size
        return image

    def _set_from_position(self, point: QPoint) -> None:
        rect = self._wheel_rect()
        center = rect.center()
        radius = rect.width() / 2
        dx = point.x() - center.x()
        dy = center.y() - point.y()
        distance = math.sqrt(dx * dx + dy * dy)
        self._saturation = max(0.0, min(1.0, distance / radius))
        self._hue = (math.atan2(dy, dx) / math.tau) % 1.0
        self.update()
        self.colorChanged.emit(self.current_color())


class ColorPreview(QWidget):
    """Current selected color preview block."""

    def __init__(self, parent=None) -> None:  # noqa: ANN001 - Qt parent type.
        super().__init__(parent)
        self.setMinimumSize(96, 72)
        self._color = QColor(255, 255, 255)

    def set_color(self, color: QColor) -> None:
        self._color = QColor(color)
        self.update()

    def paintEvent(self, _event) -> None:  # noqa: ANN001 - Qt event type.
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        rect = self.rect().adjusted(1, 1, -1, -1)
        painter.setPen(QPen(QColor(86, 96, 112), 1))
        painter.setBrush(self._color)
        painter.drawRoundedRect(rect, 6, 6)


class PaletteSwatchStrip(QWidget):
    """Wrapping swatch grid used as the main palette view."""

    selectionChanged = Signal(int)

    def __init__(self, parent=None) -> None:  # noqa: ANN001 - Qt parent type.
        super().__init__(parent)
        self.colors: list[tuple[int, int, int]] = []
        self.selected_index = -1
        self.setMinimumHeight(122)
        self.setMouseTracking(True)

    def set_colors(
        self,
        colors: Sequence[tuple[int, int, int]],
        selected_index: int | None = None,
    ) -> None:
        self.colors = list(colors)
        if selected_index is not None:
            self.selected_index = selected_index
        if not self.colors:
            self.selected_index = -1
        else:
            self.selected_index = max(0, min(self.selected_index, len(self.colors) - 1))
        self.setMinimumHeight(self._content_height())
        self.updateGeometry()
        self.update()

    def paintEvent(self, _event) -> None:  # noqa: ANN001 - Qt event type.
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        painter.fillRect(self.rect(), QColor(24, 28, 35))

        if not self.colors:
            painter.setPen(QColor(185, 192, 205))
            painter.drawText(self.rect(), Qt.AlignmentFlag.AlignCenter, "No colors yet")
            return

        for index, color in enumerate(self.colors):
            rect = self._swatch_rect(index)
            red, green, blue = color
            painter.setPen(Qt.PenStyle.NoPen)
            painter.setBrush(QColor(red, green, blue))
            painter.drawRoundedRect(rect, 5, 5)

            if index == self.selected_index:
                painter.setPen(QPen(QColor(255, 214, 102), 4))
            else:
                painter.setPen(QPen(QColor(62, 70, 84), 1))
            painter.setBrush(Qt.BrushStyle.NoBrush)
            painter.drawRoundedRect(rect.adjusted(1, 1, -1, -1), 5, 5)

            painter.setPen(_contrast_color(red, green, blue))
            painter.drawText(
                rect.adjusted(6, 6, -6, -6),
                Qt.AlignmentFlag.AlignTop | Qt.AlignmentFlag.AlignLeft,
                str(index + 1),
            )

    def mousePressEvent(self, event: QMouseEvent) -> None:
        index = self._index_at(event.position().toPoint())
        if index is None:
            return
        self.selected_index = index
        self.update()
        self.selectionChanged.emit(index)

    def sizeHint(self):  # noqa: ANN201 - Qt override.
        return self.minimumSizeHint()

    def minimumSizeHint(self):  # noqa: ANN201 - Qt override.
        return self.minimumSize().expandedTo(self.parentWidget().size() if self.parentWidget() else self.minimumSize())

    def _metrics(self) -> tuple[int, int, int, int]:
        width = max(1, self.width())
        swatch_width = 76
        swatch_height = 54
        gap = 10
        columns = max(1, (width + gap) // (swatch_width + gap))
        return swatch_width, swatch_height, gap, columns

    def _swatch_rect(self, index: int) -> QRect:
        swatch_width, swatch_height, gap, columns = self._metrics()
        row = index // columns
        column = index % columns
        left = gap + column * (swatch_width + gap)
        top = gap + row * (swatch_height + gap)
        return QRect(left, top, swatch_width, swatch_height)

    def _index_at(self, point: QPoint) -> int | None:
        for index in range(len(self.colors)):
            if self._swatch_rect(index).contains(point):
                return index
        return None

    def _content_height(self) -> int:
        if not self.colors:
            return 122
        swatch_width, swatch_height, gap, columns = self._metrics()
        rows = math.ceil(len(self.colors) / columns)
        return gap + rows * (swatch_height + gap)


class CustomPaletteEditor(QDialog):
    """Dialog for creating, editing, and saving custom palettes."""

    palettes_changed = Signal()

    def __init__(self, parent=None) -> None:  # noqa: ANN001 - Qt parent type.
        super().__init__(parent)
        self.setWindowTitle("Custom Palette Editor")
        self.resize(920, 680)
        self.colors: list[tuple[int, int, int]] = []
        self.selected_index = -1
        self.current_color = QColor(255, 255, 255)
        self.last_saved_palette: str | None = None
        self._updating_fields = False

        self.palette_combo = QComboBox()
        self.name_edit = QLineEdit()
        self.name_edit.setPlaceholderText("my_palette")
        self.count_label = QLabel("0 / 32 colors")
        self.selected_label = QLabel("Selected swatch: none")
        self.status_label = QLabel("")
        self.status_label.setWordWrap(True)
        self.status_label.setProperty("role", "status")

        self.color_wheel = ColorWheelWidget()
        self.value_slider = QSlider(Qt.Orientation.Vertical)
        self.value_slider.setRange(0, 255)
        self.value_slider.setValue(255)
        self.value_slider.setFixedWidth(34)
        self.current_preview = ColorPreview()
        self.rgb_label = QLabel("RGB 255, 255, 255")
        self.hex_label = QLabel("#FFFFFF")

        self.red_spin = self._make_rgb_spin()
        self.green_spin = self._make_rgb_spin()
        self.blue_spin = self._make_rgb_spin()
        self.hex_edit = QLineEdit("#FFFFFF")
        self.hex_edit.setMaxLength(7)

        self.swatches = PaletteSwatchStrip()
        self.swatch_scroll = QScrollArea()
        self.swatch_scroll.setWidgetResizable(True)
        self.swatch_scroll.setWidget(self.swatches)
        self.swatch_scroll.setMinimumHeight(160)

        self.table = QTableWidget(0, 3)
        self.table.setHorizontalHeaderLabels(("Index", "RGB", "HEX"))
        self.table.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeMode.Stretch)
        self.table.verticalHeader().setVisible(False)
        self.table.setSelectionBehavior(QTableWidget.SelectionBehavior.SelectRows)
        self.table.setSelectionMode(QTableWidget.SelectionMode.SingleSelection)
        self.table.setMaximumHeight(150)

        new_button = QPushButton("New Palette")
        save_button = QPushButton("Save Palette")
        duplicate_button = QPushButton("Duplicate Palette")
        delete_button = QPushButton("Delete Palette")
        add_button = QPushButton("Apply / Add Color")
        update_button = QPushButton("Update Selected Color")
        remove_button = QPushButton("Remove Selected Color")
        move_left_button = QPushButton("Move Left")
        move_right_button = QPushButton("Move Right")
        clear_button = QPushButton("Clear Palette")
        close_button = QPushButton("Close")

        self.palette_combo.currentTextChanged.connect(self.load_selected_palette)
        self.color_wheel.colorChanged.connect(self.set_current_color)
        self.value_slider.valueChanged.connect(self.color_wheel.set_value)
        self.red_spin.valueChanged.connect(self.set_current_color_from_fields)
        self.green_spin.valueChanged.connect(self.set_current_color_from_fields)
        self.blue_spin.valueChanged.connect(self.set_current_color_from_fields)
        self.hex_edit.editingFinished.connect(self.set_current_color_from_hex)
        self.swatches.selectionChanged.connect(self.select_color)
        self.table.itemSelectionChanged.connect(self.select_from_table)
        new_button.clicked.connect(self.new_palette)
        save_button.clicked.connect(self.save_palette)
        duplicate_button.clicked.connect(self.duplicate_palette)
        delete_button.clicked.connect(self.delete_palette)
        add_button.clicked.connect(self.add_color)
        update_button.clicked.connect(self.update_selected_color)
        remove_button.clicked.connect(self.remove_color)
        move_left_button.clicked.connect(self.move_color_left)
        move_right_button.clicked.connect(self.move_color_right)
        clear_button.clicked.connect(self.clear_palette)
        close_button.clicked.connect(self.accept)

        layout = QVBoxLayout()
        layout.addLayout(self._make_palette_header())
        layout.addLayout(self._make_picker_row())
        layout.addWidget(self._make_swatch_group())
        layout.addWidget(self._make_table_group())
        layout.addLayout(self._make_action_row(
            add_button,
            update_button,
            remove_button,
            move_left_button,
            move_right_button,
            clear_button,
        ))
        layout.addLayout(self._make_palette_action_row(
            new_button,
            duplicate_button,
            delete_button,
            save_button,
            close_button,
        ))
        layout.addWidget(self.status_label)
        self.setLayout(layout)
        self.setStyleSheet(self._style_sheet())

        self.refresh_palette_combo()
        self.new_palette()

    def refresh_palette_combo(self, selected: str | None = None) -> None:
        self.palette_combo.blockSignals(True)
        self.palette_combo.clear()
        self.palette_combo.addItem("")
        for name in load_custom_palettes():
            self.palette_combo.addItem(name)
        if selected:
            self.palette_combo.setCurrentText(selected)
        self.palette_combo.blockSignals(False)

    def load_selected_palette(self, name: str) -> None:
        if not name:
            return
        palettes = load_custom_palettes()
        if name not in palettes:
            return
        self.name_edit.setText(name)
        self.colors = list(palettes[name])
        self.selected_index = 0 if self.colors else -1
        if self.colors:
            self.set_current_color(QColor(*self.colors[0]), update_wheel=True)
        self.refresh_palette_view()
        self.status_message(f"Loaded palette '{name}'.")

    def new_palette(self) -> None:
        self.palette_combo.setCurrentText("")
        self.name_edit.setText("my_palette")
        self.colors = []
        self.selected_index = -1
        self.set_current_color(QColor(255, 255, 255), update_wheel=True)
        self.refresh_palette_view()
        self.status_message("New palette started. Add at least 2 colors before saving.")

    def save_palette(self) -> None:
        try:
            save_custom_palette(self.name_edit.text(), self.colors)
        except ValueError as error:
            self.status_message(str(error), error=True)
            return
        saved_name = self.name_edit.text().strip().removeprefix("custom/")
        self.last_saved_palette = f"custom/{saved_name}"
        self.refresh_palette_combo(saved_name)
        self.palettes_changed.emit()
        self.status_message(f"Palette saved as custom/{saved_name}.")

    def duplicate_palette(self) -> None:
        base_name = self.name_edit.text().strip() or "my_palette"
        self.name_edit.setText(f"{base_name}_copy")
        self.palette_combo.setCurrentText("")
        self.status_message("Duplicated palette. Save it when the new name is ready.")

    def delete_palette(self) -> None:
        name = self.name_edit.text().strip()
        if not name:
            self.status_message("Palette name must not be empty.", error=True)
            return
        confirm = QMessageBox.question(
            self,
            "Delete Palette",
            f"Delete custom palette '{name}'?",
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
            QMessageBox.StandardButton.No,
        )
        if confirm != QMessageBox.StandardButton.Yes:
            return
        try:
            delete_custom_palette(name)
        except ValueError as error:
            self.status_message(str(error), error=True)
            return
        self.refresh_palette_combo()
        self.new_palette()
        self.palettes_changed.emit()
        self.status_message("Palette deleted.")

    def add_color(self) -> None:
        if len(self.colors) >= MAX_COLORS:
            self.status_message("Custom palette can contain at most 32 colors.", error=True)
            return
        self.colors.append(self._current_rgb())
        self.selected_index = len(self.colors) - 1
        self.refresh_palette_view()
        self.status_message(f"Added color {self.selected_index + 1}.")

    def update_selected_color(self) -> None:
        if self.selected_index < 0:
            self.status_message("Select a swatch before updating it.", error=True)
            return
        self.colors[self.selected_index] = self._current_rgb()
        self.refresh_palette_view()
        self.status_message(f"Updated color {self.selected_index + 1}.")

    def remove_color(self) -> None:
        if self.selected_index < 0:
            self.status_message("Select a swatch before removing it.", error=True)
            return
        removed = self.selected_index
        self.colors.pop(removed)
        if not self.colors:
            self.selected_index = -1
        else:
            self.selected_index = min(removed, len(self.colors) - 1)
            self.set_current_color(QColor(*self.colors[self.selected_index]), update_wheel=True)
        self.refresh_palette_view()
        self.status_message("Color removed.")

    def move_color_left(self) -> None:
        if self.selected_index <= 0:
            return
        index = self.selected_index
        self.colors[index - 1], self.colors[index] = self.colors[index], self.colors[index - 1]
        self.selected_index -= 1
        self.refresh_palette_view()

    def move_color_right(self) -> None:
        if self.selected_index < 0 or self.selected_index >= len(self.colors) - 1:
            return
        index = self.selected_index
        self.colors[index + 1], self.colors[index] = self.colors[index], self.colors[index + 1]
        self.selected_index += 1
        self.refresh_palette_view()

    def clear_palette(self) -> None:
        self.colors = []
        self.selected_index = -1
        self.refresh_palette_view()
        self.status_message("Palette cleared.")

    def select_color(self, index: int) -> None:
        if not 0 <= index < len(self.colors):
            return
        self.selected_index = index
        self.set_current_color(QColor(*self.colors[index]), update_wheel=True)
        self.refresh_palette_view(sync_table=True)

    def select_from_table(self) -> None:
        selected = self.table.selectionModel().selectedRows()
        if not selected:
            return
        index = selected[0].row()
        if index != self.selected_index:
            self.select_color(index)

    def set_current_color(self, color: QColor, update_wheel: bool = False) -> None:
        if not color.isValid():
            return
        self.current_color = QColor(color)
        if update_wheel:
            self.color_wheel.set_color(self.current_color)
            self.value_slider.blockSignals(True)
            self.value_slider.setValue(self.current_color.value())
            self.value_slider.blockSignals(False)
        self._update_current_fields()

    def set_current_color_from_fields(self) -> None:
        if self._updating_fields:
            return
        self.set_current_color(
            QColor(self.red_spin.value(), self.green_spin.value(), self.blue_spin.value()),
            update_wheel=True,
        )

    def set_current_color_from_hex(self) -> None:
        if self._updating_fields:
            return
        text = self.hex_edit.text().strip()
        if not text.startswith("#"):
            text = f"#{text}"
        color = QColor(text)
        if not color.isValid() or len(text) != 7:
            self.status_message("HEX color must use #RRGGBB format.", error=True)
            self._update_current_fields()
            return
        self.set_current_color(color, update_wheel=True)

    def refresh_palette_view(self, sync_table: bool = False) -> None:
        self.swatches.set_colors(self.colors, self.selected_index)
        self.count_label.setText(f"{len(self.colors)} / {MAX_COLORS} colors")
        if self.selected_index < 0:
            self.selected_label.setText("Selected swatch: none")
        else:
            self.selected_label.setText(f"Selected swatch: {self.selected_index + 1}")
        self.refresh_table(select_row=self.selected_index if sync_table else None)

    def refresh_table(self, select_row: int | None = None) -> None:
        self.table.blockSignals(True)
        self.table.setRowCount(len(self.colors))
        for row, color in enumerate(self.colors):
            red, green, blue = color
            values = (
                str(row + 1),
                f"{red}, {green}, {blue}",
                f"#{red:02X}{green:02X}{blue:02X}",
            )
            for column, value in enumerate(values):
                item = QTableWidgetItem(value)
                item.setFlags(item.flags() & ~Qt.ItemFlag.ItemIsEditable)
                if column == 0:
                    item.setBackground(QColor(red, green, blue))
                    item.setForeground(_contrast_color(red, green, blue))
                self.table.setItem(row, column, item)
        if select_row is not None and 0 <= select_row < len(self.colors):
            self.table.selectRow(select_row)
        else:
            self.table.clearSelection()
        self.table.blockSignals(False)

    def status_message(self, message: str, error: bool = False) -> None:
        self.status_label.setText(message)
        self.status_label.setProperty("error", error)
        self.status_label.style().unpolish(self.status_label)
        self.status_label.style().polish(self.status_label)
        parent = self.parent()
        if parent is not None and hasattr(parent, "status_label"):
            parent.status_label.setText(message)

    def _make_palette_header(self) -> QHBoxLayout:
        form = QFormLayout()
        form.addRow("Existing Custom Palette", self.palette_combo)
        form.addRow("Palette Name", self.name_edit)

        info = QVBoxLayout()
        info.addWidget(QLabel("Custom palettes are saved in palettes/custom/."))
        info.addWidget(self.count_label)
        info.addWidget(self.selected_label)
        info.addStretch()

        row = QHBoxLayout()
        row.addLayout(form, stretch=2)
        row.addLayout(info, stretch=1)
        return row

    def _make_picker_row(self) -> QHBoxLayout:
        picker_group = QGroupBox("Color Picker")
        picker_layout = QHBoxLayout()
        picker_layout.addWidget(self.color_wheel, stretch=1)
        picker_layout.addWidget(self.value_slider)
        picker_group.setLayout(picker_layout)

        current_group = QGroupBox("Current Color")
        current_layout = QVBoxLayout()
        current_layout.addWidget(self.current_preview)
        current_layout.addWidget(self.rgb_label)
        current_layout.addWidget(self.hex_label)

        precision = QFormLayout()
        precision.addRow("R", self.red_spin)
        precision.addRow("G", self.green_spin)
        precision.addRow("B", self.blue_spin)
        precision.addRow("HEX", self.hex_edit)
        current_layout.addLayout(precision)
        current_layout.addStretch()
        current_group.setLayout(current_layout)

        row = QHBoxLayout()
        row.addWidget(picker_group, stretch=2)
        row.addWidget(current_group, stretch=1)
        return row

    def _make_swatch_group(self) -> QGroupBox:
        group = QGroupBox("Palette Swatches")
        layout = QVBoxLayout()
        layout.addWidget(self.swatch_scroll)
        group.setLayout(layout)
        return group

    def _make_table_group(self) -> QGroupBox:
        group = QGroupBox("Color Values")
        layout = QVBoxLayout()
        layout.addWidget(self.table)
        group.setLayout(layout)
        return group

    def _make_action_row(self, *buttons: QPushButton) -> QGridLayout:
        layout = QGridLayout()
        for index, button in enumerate(buttons):
            layout.addWidget(button, index // 3, index % 3)
        return layout

    def _make_palette_action_row(self, *buttons: QPushButton) -> QHBoxLayout:
        layout = QHBoxLayout()
        for button in buttons:
            layout.addWidget(button)
        return layout

    def _make_rgb_spin(self) -> QSpinBox:
        spin = QSpinBox()
        spin.setRange(0, 255)
        spin.setButtonSymbols(QAbstractSpinBox.ButtonSymbols.NoButtons)
        return spin

    def _current_rgb(self) -> tuple[int, int, int]:
        return (
            self.current_color.red(),
            self.current_color.green(),
            self.current_color.blue(),
        )

    def _update_current_fields(self) -> None:
        red, green, blue = self._current_rgb()
        hex_value = f"#{red:02X}{green:02X}{blue:02X}"
        self.current_preview.set_color(self.current_color)
        self.rgb_label.setText(f"RGB {red}, {green}, {blue}")
        self.hex_label.setText(hex_value)

        self._updating_fields = True
        self.red_spin.setValue(red)
        self.green_spin.setValue(green)
        self.blue_spin.setValue(blue)
        self.hex_edit.setText(hex_value)
        self._updating_fields = False

    def _style_sheet(self) -> str:
        return """
            QDialog {
                background: #151922;
                color: #E8ECF2;
            }
            QGroupBox {
                border: 1px solid #354052;
                border-radius: 6px;
                margin-top: 10px;
                padding: 10px;
                font-weight: 600;
            }
            QGroupBox::title {
                subcontrol-origin: margin;
                left: 10px;
                padding: 0 4px;
            }
            QLabel {
                color: #E8ECF2;
            }
            QLabel[role="status"] {
                color: #AEB8C8;
                padding: 4px;
            }
            QLabel[error="true"] {
                color: #FF9F9F;
            }
            QLineEdit, QSpinBox, QComboBox, QTableWidget {
                background: #202631;
                color: #F5F7FA;
                border: 1px solid #3C4658;
                border-radius: 4px;
                padding: 4px;
                selection-background-color: #446D99;
            }
            QTableWidget {
                gridline-color: #3C4658;
            }
            QHeaderView::section {
                background: #252D3A;
                color: #E8ECF2;
                border: 0;
                padding: 5px;
            }
            QPushButton {
                background: #2B3545;
                color: #F5F7FA;
                border: 1px solid #4B5A70;
                border-radius: 5px;
                padding: 7px 10px;
                min-height: 24px;
            }
            QPushButton:hover {
                background: #344258;
            }
            QPushButton:pressed {
                background: #243044;
            }
            QScrollArea {
                border: 1px solid #354052;
                background: #181D26;
            }
            QSlider::groove:vertical {
                background: #303A4A;
                width: 8px;
                border-radius: 4px;
            }
            QSlider::handle:vertical {
                background: #FFD666;
                height: 16px;
                margin: 0 -5px;
                border-radius: 8px;
            }
        """
