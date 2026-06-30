"""Basic PySide6 preview window for the Ditter image pipeline."""

from __future__ import annotations

import shutil
import sys
from pathlib import Path

from PIL import Image

from PySide6.QtCore import QObject, Qt, QThread, QTimer, QUrl, Signal, Slot
from PySide6.QtGui import QColor, QDesktopServices
from PySide6.QtWidgets import (
    QApplication,
    QButtonGroup,
    QCheckBox,
    QColorDialog,
    QComboBox,
    QDoubleSpinBox,
    QFileDialog,
    QFormLayout,
    QGridLayout,
    QGroupBox,
    QHBoxLayout,
    QHeaderView,
    QInputDialog,
    QLabel,
    QMainWindow,
    QMessageBox,
    QProgressBar,
    QPushButton,
    QRadioButton,
    QScrollArea,
    QSpinBox,
    QTableWidget,
    QTableWidgetItem,
    QTabWidget,
    QVBoxLayout,
    QWidget,
)

from image_viewer import MaskPaintImageView, ZoomableImageView
from main import (
    INPUT_PATH,
    LATEST_OUTPUT_DIR,
    MASK_PATH,
    OUTPUT_DIR,
    RUNS_OUTPUT_DIR,
    process_images,
)
from layers import (
    PROJECT_PATH,
    create_default_layer_project,
    create_base_layer,
    create_layer,
    delete_layer,
    duplicate_layer,
    layer_to_dict,
    load_layer_project,
    move_layer_down,
    move_layer_up,
    resize_layer_masks,
    save_layer_project,
)
from palette_editor import CustomPaletteEditor
from palettes import list_palette_names, list_palette_sizes
from settings_manager import (
    clear_settings_history,
    collect_current_settings,
    delete_settings_history_entry,
    load_settings_history,
    reset_gui_to_defaults,
    restore_settings_history_entry,
    save_settings_history_entry,
)

DARK_STYLESHEET = """
QMainWindow, QWidget {
    background-color: #0d0d0d;
    color: #e6e6e6;
}
QLabel {
    color: #e6e6e6;
}
QGroupBox {
    border: 1px solid #444;
    border-radius: 4px;
    margin-top: 16px;
    padding: 10px;
}
QGroupBox::title {
    subcontrol-origin: margin;
    left: 10px;
    padding: 0 4px;
    color: #f0f0f0;
}
QPushButton {
    background-color: #292929;
    color: #f0f0f0;
    border: 1px solid #555;
    border-radius: 4px;
    padding: 7px 12px;
    min-height: 32px;
    min-width: 120px;
}
QPushButton:disabled {
    background-color: #181818;
    color: #777;
    border-color: #333;
}
QPushButton:hover {
    background-color: #444;
    border-color: #888;
}
QPushButton:pressed {
    background-color: #1d1d1d;
}
QComboBox, QDoubleSpinBox, QSpinBox {
    background-color: #242424;
    color: #f0f0f0;
    border: 1px solid #555;
    border-radius: 4px;
    padding: 5px 10px;
    min-width: 110px;
}
QComboBox:hover, QDoubleSpinBox:hover, QSpinBox:hover {
    border-color: #888;
}
QComboBox QAbstractItemView {
    background-color: #242424;
    color: #f0f0f0;
    selection-background-color: #505050;
}
QScrollArea {
    border: none;
    background-color: #0d0d0d;
}
QTabWidget::pane {
    border: 1px solid #444;
    background-color: #0d0d0d;
    top: -1px;
}
QTabBar::tab {
    background-color: #242424;
    color: #e6e6e6;
    border: 1px solid #444;
    padding: 8px 14px;
    min-width: 110px;
}
QTabBar::tab:selected {
    background-color: #3a3a3a;
    color: #ffffff;
    border-color: #777;
}
QTabBar::tab:hover {
    background-color: #333;
}
QHeaderView::section {
    background-color: #292929;
    color: #f0f0f0;
    border: 1px solid #555;
    padding: 5px;
}
QTableWidget {
    background-color: #1c1c1c;
    color: #f0f0f0;
    gridline-color: #555;
    selection-background-color: #3d5f78;
    selection-color: #ffffff;
}
QProgressBar {
    background-color: #1c1c1c;
    color: #f0f0f0;
    border: 1px solid #555;
    border-radius: 4px;
    min-height: 18px;
    text-align: center;
}
QProgressBar::chunk {
    background-color: #3d8f70;
    border-radius: 3px;
}
"""


class ProcessingWorker(QObject):
    """Runs image processing off the GUI thread and reports by signal."""

    started = Signal()
    progress = Signal(int, str)
    finished = Signal(dict)
    error = Signal(str)

    def __init__(self, settings: dict) -> None:
        super().__init__()
        self.settings = settings

    @Slot()
    def run(self) -> None:
        self.started.emit()
        try:
            settings = dict(self.settings)
            settings["progress_callback"] = self.progress.emit
            result = process_images(**settings)
        except (Exception, SystemExit) as error:
            self.error.emit(str(error))
            return
        self.finished.emit(result)


class DitterWindow(QMainWindow):
    def __init__(self) -> None:
        super().__init__()
        self.setWindowTitle("Ditter")
        self.resize(1000, 600)
        self.setStyleSheet(DARK_STYLESHEET)

        self.input_preview = MaskPaintImageView("No input image loaded. Click Load Image.")
        self.output_preview = ZoomableImageView("No output yet. Click Run Processing.")
        self.status_label = QLabel("Ready. Load image/mask or click Run Processing.")
        self.progress_label = QLabel("")
        self.progress_bar = QProgressBar()
        self.progress_bar.setRange(0, 100)
        self.progress_bar.setValue(0)
        self.progress_bar.setTextVisible(True)
        self.progress_bar.hide()
        self.progress_label.hide()
        self.input_loaded = False
        self.project_loaded = False
        self.processing_thread: QThread | None = None
        self.processing_worker: ProcessingWorker | None = None
        self.layer_project: dict | None = None
        self.active_layer_id: str | None = None
        self.refreshing_layers = False
        self.base_algorithm_combo = QComboBox()
        self.override_algorithm_combo = QComboBox()
        self.base_algorithm_combo.addItems(("bayer", "floyd"))
        self.override_algorithm_combo.addItems(("bayer", "floyd"))
        self.override_algorithm_combo.setCurrentText("floyd")
        self.final_output_mode_combo = QComboBox()
        self.final_output_mode_combo.addItem("Soft blend", "soft")
        self.final_output_mode_combo.addItem("Quantized palette", "quantized")
        self.palette_name_combo = QComboBox()
        self.palette_name_combo.addItems(list_palette_names())
        self.palette_name_combo.setCurrentText("night_sunset")
        self.palette_size_combo = QComboBox()
        for palette_size in list_palette_sizes():
            self.palette_size_combo.addItem(str(palette_size), palette_size)
        self.palette_size_combo.setCurrentText("16")
        self.floyd_strength_control = QDoubleSpinBox()
        self.floyd_strength_control.setRange(0.0, 1.0)
        self.floyd_strength_control.setSingleStep(0.05)
        self.floyd_strength_control.setDecimals(2)
        self.floyd_strength_control.setValue(0.6)
        self.bayer_strength_control = QDoubleSpinBox()
        self.bayer_strength_control.setRange(0.0, 40.0)
        self.bayer_strength_control.setSingleStep(1.0)
        self.bayer_strength_control.setDecimals(1)
        self.bayer_strength_control.setValue(18.0)
        self.mask_blur_control = QDoubleSpinBox()
        self.mask_blur_control.setRange(0.0, 50.0)
        self.mask_blur_control.setSingleStep(1.0)
        self.mask_blur_control.setDecimals(1)
        self.mask_blur_control.setValue(8.0)
        self.brightness_control = QDoubleSpinBox()
        self.brightness_control.setRange(0.0, 2.0)
        self.brightness_control.setSingleStep(0.05)
        self.brightness_control.setDecimals(2)
        self.brightness_control.setValue(1.0)
        self.contrast_control = QDoubleSpinBox()
        self.contrast_control.setRange(0.0, 2.0)
        self.contrast_control.setSingleStep(0.05)
        self.contrast_control.setDecimals(2)
        self.contrast_control.setValue(1.0)
        self.gamma_control = QDoubleSpinBox()
        self.gamma_control.setRange(0.2, 3.0)
        self.gamma_control.setSingleStep(0.05)
        self.gamma_control.setDecimals(2)
        self.gamma_control.setValue(1.0)
        self.saturation_control = QDoubleSpinBox()
        self.saturation_control.setRange(0.0, 2.0)
        self.saturation_control.setSingleStep(0.05)
        self.saturation_control.setDecimals(2)
        self.saturation_control.setValue(1.0)
        self.enable_mask_painting_check = QCheckBox("Enable Mask Painting")
        self.show_mask_overlay_check = QCheckBox("Show Mask Overlay")
        self.show_mask_overlay_check.setChecked(True)
        self.brush_size_control = QSpinBox()
        self.brush_size_control.setRange(1, 300)
        self.brush_size_control.setValue(40)
        self.brush_opacity_control = QDoubleSpinBox()
        self.brush_opacity_control.setRange(0.05, 1.0)
        self.brush_opacity_control.setSingleStep(0.05)
        self.brush_opacity_control.setDecimals(2)
        self.brush_opacity_control.setValue(1.0)
        self.paint_override_radio = QRadioButton("Paint Layer Mask")
        self.erase_override_radio = QRadioButton("Erase Layer Mask")
        self.paint_override_radio.setChecked(True)
        self.mask_mode_group = QButtonGroup(self)
        self.mask_mode_group.addButton(self.paint_override_radio)
        self.mask_mode_group.addButton(self.erase_override_radio)
        self.layers_table = QTableWidget(0, 7)
        self.layers_table.setHorizontalHeaderLabels(
            ("Visible", "Name", "Type", "Algorithm", "Opacity", "Locked", "Active")
        )
        self.layers_table.setMinimumWidth(680)
        self.layers_table.setMinimumHeight(170)
        self.layers_table.horizontalHeader().setSectionResizeMode(
            0, QHeaderView.ResizeMode.ResizeToContents
        )
        self.layers_table.horizontalHeader().setSectionResizeMode(
            1, QHeaderView.ResizeMode.Stretch
        )
        self.layers_table.horizontalHeader().setSectionResizeMode(
            2, QHeaderView.ResizeMode.ResizeToContents
        )
        self.layers_table.horizontalHeader().setSectionResizeMode(
            3, QHeaderView.ResizeMode.ResizeToContents
        )
        self.layers_table.horizontalHeader().setSectionResizeMode(
            4, QHeaderView.ResizeMode.ResizeToContents
        )
        self.layers_table.horizontalHeader().setSectionResizeMode(
            5, QHeaderView.ResizeMode.ResizeToContents
        )
        self.layers_table.horizontalHeader().setSectionResizeMode(
            6, QHeaderView.ResizeMode.ResizeToContents
        )
        self.layers_table.setSelectionBehavior(QTableWidget.SelectionBehavior.SelectRows)
        self.layers_table.setSelectionMode(QTableWidget.SelectionMode.SingleSelection)
        self.active_layer_algorithm_combo = QComboBox()
        self.active_layer_algorithm_combo.addItems(("none", "bayer", "floyd"))
        self.active_layer_opacity_control = QDoubleSpinBox()
        self.active_layer_opacity_control.setRange(0.0, 1.0)
        self.active_layer_opacity_control.setSingleStep(0.05)
        self.active_layer_opacity_control.setDecimals(2)
        self.active_layer_opacity_control.setValue(1.0)
        self.settings_history_table = QTableWidget(0, 11)
        self.settings_history_table.setHorizontalHeaderLabels(
            (
                "Time",
                "Reason",
                "Palette",
                "Palette Size",
                "Final Mode",
                "Brightness",
                "Contrast",
                "Gamma",
                "Saturation",
                "Layer Count",
                "Output Run Dir",
            )
        )
        self.settings_history_table.setSelectionBehavior(
            QTableWidget.SelectionBehavior.SelectRows
        )
        self.settings_history_table.setSelectionMode(
            QTableWidget.SelectionMode.SingleSelection
        )
        self.settings_history_table.setEditTriggers(
            QTableWidget.EditTrigger.NoEditTriggers
        )
        self.settings_history_table.horizontalHeader().setSectionResizeMode(
            QHeaderView.ResizeMode.ResizeToContents
        )
        self.settings_history_table.horizontalHeader().setSectionResizeMode(
            0, QHeaderView.ResizeMode.Stretch
        )
        self.settings_history_table.setMinimumHeight(220)

        load_image_button = QPushButton("Load Image")
        load_mask_button = QPushButton("Load Mask")
        show_mask_button = QPushButton("Show Mask Preview")
        self.process_button = QPushButton("Run Processing")
        self.process_button.setMinimumWidth(150)
        open_outputs_button = QPushButton("Open Outputs Folder")
        load_latest_button = QPushButton("Load Latest Output")
        edit_palettes_button = QPushButton("Edit Custom Palettes")
        clear_mask_button = QPushButton("Clear Mask")
        invert_mask_button = QPushButton("Invert Mask")
        save_mask_button = QPushButton("Save Mask")
        reload_mask_button = QPushButton("Reload Mask")
        add_layer_button = QPushButton("Add Layer")
        delete_layer_button = QPushButton("Delete Layer")
        duplicate_layer_button = QPushButton("Duplicate Layer")
        move_layer_up_button = QPushButton("Move Up")
        move_layer_down_button = QPushButton("Move Down")
        rename_layer_button = QPushButton("Rename Layer")
        overlay_color_button = QPushButton("Overlay Color")
        clear_active_mask_button = QPushButton("Clear Active Layer Mask")
        invert_active_mask_button = QPushButton("Invert Active Layer Mask")
        save_active_mask_button = QPushButton("Save Active Layer Mask")
        reload_active_mask_button = QPushButton("Reload Active Layer Mask")
        fit_input_button = QPushButton("Fit")
        input_100_button = QPushButton("100%")
        input_zoom_in_button = QPushButton("Zoom In")
        input_zoom_out_button = QPushButton("Zoom Out")
        fit_output_button = QPushButton("Fit")
        output_100_button = QPushButton("100%")
        output_zoom_in_button = QPushButton("Zoom In")
        output_zoom_out_button = QPushButton("Zoom Out")
        reset_settings_button = QPushButton("Reset Settings to Defaults")
        save_snapshot_button = QPushButton("Save Snapshot")
        restore_snapshot_button = QPushButton("Restore Selected")
        delete_snapshot_button = QPushButton("Delete Selected")
        clear_history_button = QPushButton("Clear History")
        refresh_history_button = QPushButton("Refresh History")

        load_image_button.clicked.connect(self.load_image)
        load_mask_button.clicked.connect(self.load_mask)
        show_mask_button.clicked.connect(self.show_mask_preview)
        self.process_button.clicked.connect(self.run_processing)
        open_outputs_button.clicked.connect(self.open_outputs_folder)
        load_latest_button.clicked.connect(self.load_latest_output)
        edit_palettes_button.clicked.connect(self.open_palette_editor)
        self.enable_mask_painting_check.toggled.connect(self.set_mask_painting_enabled)
        self.show_mask_overlay_check.toggled.connect(self.set_mask_overlay_visible)
        self.brush_size_control.valueChanged.connect(self.set_brush_size)
        self.brush_opacity_control.valueChanged.connect(self.set_brush_opacity)
        self.paint_override_radio.toggled.connect(self.set_mask_paint_mode)
        clear_mask_button.clicked.connect(self.clear_mask)
        invert_mask_button.clicked.connect(self.invert_mask)
        save_mask_button.clicked.connect(self.save_mask)
        reload_mask_button.clicked.connect(self.reload_mask)
        add_layer_button.clicked.connect(self.add_layer)
        delete_layer_button.clicked.connect(self.delete_active_layer)
        duplicate_layer_button.clicked.connect(self.duplicate_active_layer)
        move_layer_up_button.clicked.connect(self.move_active_layer_up)
        move_layer_down_button.clicked.connect(self.move_active_layer_down)
        rename_layer_button.clicked.connect(self.rename_active_layer)
        overlay_color_button.clicked.connect(self.choose_active_overlay_color)
        clear_active_mask_button.clicked.connect(self.clear_mask)
        invert_active_mask_button.clicked.connect(self.invert_mask)
        save_active_mask_button.clicked.connect(self.save_mask)
        reload_active_mask_button.clicked.connect(self.reload_mask)
        self.layers_table.itemChanged.connect(self.on_layer_item_changed)
        self.layers_table.itemSelectionChanged.connect(self.on_layer_selection_changed)
        self.active_layer_algorithm_combo.currentTextChanged.connect(
            self.set_active_layer_algorithm
        )
        self.active_layer_opacity_control.valueChanged.connect(
            self.set_active_layer_opacity
        )
        fit_input_button.clicked.connect(self.input_preview.fit_to_view)
        input_100_button.clicked.connect(self.input_preview.reset_zoom)
        input_zoom_in_button.clicked.connect(self.input_preview.zoom_in)
        input_zoom_out_button.clicked.connect(self.input_preview.zoom_out)
        fit_output_button.clicked.connect(self.output_preview.fit_to_view)
        output_100_button.clicked.connect(self.output_preview.reset_zoom)
        output_zoom_in_button.clicked.connect(self.output_preview.zoom_in)
        output_zoom_out_button.clicked.connect(self.output_preview.zoom_out)
        reset_settings_button.clicked.connect(self.reset_settings_to_defaults)
        save_snapshot_button.clicked.connect(self.save_settings_snapshot)
        restore_snapshot_button.clicked.connect(self.restore_selected_settings_snapshot)
        delete_snapshot_button.clicked.connect(self.delete_selected_settings_snapshot)
        clear_history_button.clicked.connect(self.clear_settings_history_entries)
        refresh_history_button.clicked.connect(self.refresh_settings_history_table)

        input_zoom_controls = QHBoxLayout()
        input_zoom_controls.setSpacing(6)
        input_zoom_controls.addWidget(fit_input_button)
        input_zoom_controls.addWidget(input_100_button)
        input_zoom_controls.addWidget(input_zoom_in_button)
        input_zoom_controls.addWidget(input_zoom_out_button)

        input_group = QGroupBox("Input Image")
        input_column = QVBoxLayout()
        input_column.setContentsMargins(8, 8, 8, 8)
        input_column.setSpacing(6)
        input_column.addWidget(self.input_preview)
        input_column.addLayout(input_zoom_controls)
        input_group.setLayout(input_column)

        output_zoom_controls = QHBoxLayout()
        output_zoom_controls.setSpacing(6)
        output_zoom_controls.addWidget(fit_output_button)
        output_zoom_controls.addWidget(output_100_button)
        output_zoom_controls.addWidget(output_zoom_in_button)
        output_zoom_controls.addWidget(output_zoom_out_button)

        output_group = QGroupBox("Processed Output")
        output_column = QVBoxLayout()
        output_column.setContentsMargins(8, 8, 8, 8)
        output_column.setSpacing(6)
        output_column.addWidget(self.output_preview)
        output_column.addLayout(output_zoom_controls)
        output_group.setLayout(output_column)

        previews = QHBoxLayout()
        previews.setContentsMargins(0, 0, 0, 0)
        previews.setSpacing(12)
        previews.addWidget(input_group)
        previews.addWidget(output_group)

        file_group = QGroupBox("File Controls")
        file_controls = QGridLayout()
        file_controls.setSpacing(8)
        file_controls.setColumnStretch(0, 1)
        file_controls.setColumnStretch(1, 1)
        file_controls.addWidget(load_image_button, 0, 0)
        file_controls.addWidget(load_mask_button, 0, 1)
        file_controls.addWidget(show_mask_button, 1, 0)
        file_controls.addWidget(open_outputs_button, 1, 1)
        file_controls.addWidget(load_latest_button, 2, 0, 1, 2)
        file_group.setLayout(file_controls)

        processing_group = QGroupBox("Processing Controls")
        processing_controls = QFormLayout()
        processing_controls.setContentsMargins(0, 0, 0, 0)
        processing_controls.setHorizontalSpacing(12)
        processing_controls.setVerticalSpacing(8)
        processing_controls.setLabelAlignment(Qt.AlignmentFlag.AlignRight)
        processing_controls.setFieldGrowthPolicy(
            QFormLayout.FieldGrowthPolicy.AllNonFixedFieldsGrow
        )
        processing_controls.addRow("Default Layer Algorithm", self.base_algorithm_combo)
        processing_controls.addRow(
            "Legacy Override Algorithm", self.override_algorithm_combo
        )
        processing_controls.addRow(
            "Final Output Mode", self.final_output_mode_combo
        )
        processing_controls.addRow(
            "Floyd Error Strength", self.floyd_strength_control
        )
        processing_controls.addRow("Bayer Strength", self.bayer_strength_control)
        processing_controls.addRow("Mask Blur Radius", self.mask_blur_control)
        self.process_button.setMinimumWidth(180)
        processing_controls.addRow("", self.process_button)
        processing_controls.addRow("", reset_settings_button)
        processing_group.setLayout(processing_controls)

        preprocessing_group = QGroupBox("Preprocessing")
        preprocessing_controls = QFormLayout()
        preprocessing_controls.setContentsMargins(0, 0, 0, 0)
        preprocessing_controls.setHorizontalSpacing(12)
        preprocessing_controls.setVerticalSpacing(8)
        preprocessing_controls.setLabelAlignment(Qt.AlignmentFlag.AlignRight)
        preprocessing_controls.setFieldGrowthPolicy(
            QFormLayout.FieldGrowthPolicy.AllNonFixedFieldsGrow
        )
        preprocessing_controls.addRow("Brightness", self.brightness_control)
        preprocessing_controls.addRow("Contrast", self.contrast_control)
        preprocessing_controls.addRow("Gamma", self.gamma_control)
        preprocessing_controls.addRow("Saturation", self.saturation_control)
        preprocessing_group.setLayout(preprocessing_controls)

        palette_group = QGroupBox("Palette")
        palette_controls = QFormLayout()
        palette_controls.setContentsMargins(0, 0, 0, 0)
        palette_controls.setHorizontalSpacing(12)
        palette_controls.setVerticalSpacing(8)
        palette_controls.setLabelAlignment(Qt.AlignmentFlag.AlignRight)
        palette_controls.setFieldGrowthPolicy(
            QFormLayout.FieldGrowthPolicy.AllNonFixedFieldsGrow
        )
        palette_controls.addRow("Palette Preset", self.palette_name_combo)
        palette_controls.addRow("Palette Size", self.palette_size_combo)
        palette_controls.addRow("", edit_palettes_button)
        palette_group.setLayout(palette_controls)

        settings_history_group = QGroupBox("Settings History")
        settings_history_layout = QVBoxLayout()
        settings_history_layout.setSpacing(10)
        history_buttons = QGridLayout()
        history_buttons.setSpacing(8)
        history_buttons.addWidget(save_snapshot_button, 0, 0)
        history_buttons.addWidget(restore_snapshot_button, 0, 1)
        history_buttons.addWidget(delete_snapshot_button, 0, 2)
        history_buttons.addWidget(clear_history_button, 1, 0)
        history_buttons.addWidget(refresh_history_button, 1, 1)
        settings_history_layout.addWidget(self.settings_history_table)
        settings_history_layout.addLayout(history_buttons)
        settings_history_group.setLayout(settings_history_layout)

        layers_group = QGroupBox("Layers")
        layers_layout = QVBoxLayout()
        layers_layout.setSpacing(10)
        layer_buttons = QGridLayout()
        layer_buttons.setSpacing(8)
        layer_buttons.addWidget(add_layer_button, 0, 0)
        layer_buttons.addWidget(delete_layer_button, 0, 1)
        layer_buttons.addWidget(duplicate_layer_button, 0, 2)
        layer_buttons.addWidget(move_layer_up_button, 1, 0)
        layer_buttons.addWidget(move_layer_down_button, 1, 1)
        layer_buttons.addWidget(rename_layer_button, 1, 2)
        active_layer_controls = QFormLayout()
        active_layer_controls.setContentsMargins(0, 0, 0, 0)
        active_layer_controls.setHorizontalSpacing(12)
        active_layer_controls.setVerticalSpacing(8)
        active_layer_controls.setLabelAlignment(Qt.AlignmentFlag.AlignRight)
        active_layer_controls.setFieldGrowthPolicy(
            QFormLayout.FieldGrowthPolicy.AllNonFixedFieldsGrow
        )
        active_layer_controls.addRow("Algorithm", self.active_layer_algorithm_combo)
        active_layer_controls.addRow("Opacity", self.active_layer_opacity_control)
        active_layer_buttons = QGridLayout()
        active_layer_buttons.setSpacing(8)
        active_layer_buttons.setColumnStretch(0, 1)
        active_layer_buttons.setColumnStretch(1, 1)
        active_layer_buttons.addWidget(overlay_color_button, 0, 0)
        active_layer_buttons.addWidget(clear_active_mask_button, 0, 1)
        active_layer_buttons.addWidget(invert_active_mask_button, 1, 0)
        active_layer_buttons.addWidget(save_active_mask_button, 1, 1)
        active_layer_buttons.addWidget(reload_active_mask_button, 2, 0)
        layers_layout.addWidget(self.layers_table)
        layers_layout.addLayout(layer_buttons)
        layers_layout.addLayout(active_layer_controls)
        layers_layout.addLayout(active_layer_buttons)
        layers_group.setLayout(layers_layout)

        mask_painting_group = QGroupBox("Mask Painting")
        mask_painting_controls = QFormLayout()
        mask_painting_controls.setContentsMargins(0, 0, 0, 0)
        mask_painting_controls.setHorizontalSpacing(12)
        mask_painting_controls.setVerticalSpacing(8)
        mask_painting_controls.setLabelAlignment(Qt.AlignmentFlag.AlignRight)
        mask_painting_controls.setFieldGrowthPolicy(
            QFormLayout.FieldGrowthPolicy.AllNonFixedFieldsGrow
        )
        mask_painting_controls.addRow("", self.enable_mask_painting_check)
        mask_painting_controls.addRow("", self.show_mask_overlay_check)
        mask_painting_controls.addRow("Brush Size", self.brush_size_control)
        mask_painting_controls.addRow("Brush Opacity", self.brush_opacity_control)
        mask_painting_controls.addRow("", self.paint_override_radio)
        mask_painting_controls.addRow("", self.erase_override_radio)
        mask_buttons = QGridLayout()
        mask_buttons.setSpacing(8)
        mask_buttons.addWidget(clear_mask_button, 0, 0)
        mask_buttons.addWidget(invert_mask_button, 0, 1)
        mask_buttons.addWidget(save_mask_button, 1, 0)
        mask_buttons.addWidget(reload_mask_button, 1, 1)
        mask_painting_controls.addRow("", mask_buttons)
        mask_painting_group.setLayout(mask_painting_controls)

        tool_tabs = QTabWidget()
        tool_tabs.setDocumentMode(True)
        tool_tabs.setMinimumHeight(260)
        tool_tabs.addTab(self.make_scroll_tab(file_group), "File")
        tool_tabs.addTab(self.make_scroll_tab(layers_group), "Layers")
        tool_tabs.addTab(self.make_scroll_tab(mask_painting_group), "Mask Painting")
        tool_tabs.addTab(self.make_scroll_tab(processing_group), "Processing")
        tool_tabs.addTab(self.make_scroll_tab(preprocessing_group), "Preprocessing")
        tool_tabs.addTab(self.make_scroll_tab(palette_group), "Palette")
        tool_tabs.addTab(self.make_scroll_tab(settings_history_group), "Settings History")

        layout = QVBoxLayout()
        layout.setContentsMargins(12, 12, 12, 10)
        layout.setSpacing(10)
        layout.addLayout(previews, stretch=1)
        layout.addWidget(tool_tabs)
        layout.addWidget(self.status_label)
        layout.addWidget(self.progress_label)
        layout.addWidget(self.progress_bar)

        container = QWidget()
        container.setLayout(layout)
        self.setCentralWidget(container)

        self.image_required_controls = [
            self.process_button,
            load_mask_button,
            show_mask_button,
            add_layer_button,
            delete_layer_button,
            duplicate_layer_button,
            move_layer_up_button,
            move_layer_down_button,
            rename_layer_button,
            overlay_color_button,
            clear_active_mask_button,
            invert_active_mask_button,
            save_active_mask_button,
            reload_active_mask_button,
            self.layers_table,
            self.active_layer_algorithm_combo,
            self.active_layer_opacity_control,
            self.enable_mask_painting_check,
            self.show_mask_overlay_check,
            self.brush_size_control,
            self.brush_opacity_control,
            self.paint_override_radio,
            self.erase_override_radio,
            clear_mask_button,
            invert_mask_button,
            save_mask_button,
            reload_mask_button,
        ]
        self.mask_edit_controls = [
            load_mask_button,
            show_mask_button,
            clear_active_mask_button,
            invert_active_mask_button,
            save_active_mask_button,
            reload_active_mask_button,
            self.active_layer_algorithm_combo,
            self.active_layer_opacity_control,
            self.enable_mask_painting_check,
            self.show_mask_overlay_check,
            self.brush_size_control,
            self.brush_opacity_control,
            self.paint_override_radio,
            self.erase_override_radio,
            clear_mask_button,
            invert_mask_button,
            save_mask_button,
            reload_mask_button,
        ]

        try:
            if INPUT_PATH.is_file():
                self.load_input_preview_and_project()
            else:
                self.set_input_loaded(False)
        except (OSError, ValueError) as error:
            self.status_label.setText(f"Error: {error}")
            self.set_input_loaded(False)
        self.refresh_settings_history_table()

    def make_scroll_tab(self, content: QWidget) -> QScrollArea:
        scroll_area = QScrollArea()
        scroll_area.setWidgetResizable(True)
        scroll_area.setFrameShape(QScrollArea.Shape.NoFrame)
        scroll_area.setWidget(content)
        return scroll_area

    def set_input_loaded(self, loaded: bool) -> None:
        self.input_loaded = loaded
        if not loaded:
            self.project_loaded = False
            self.layer_project = None
            self.active_layer_id = None
            self.layers_table.setRowCount(0)
        for widget in getattr(self, "image_required_controls", []):
            widget.setEnabled(loaded)
        if not loaded:
            self.status_label.setText("Ready. Load image/mask or click Run Processing.")
            self.reset_processing_progress()
        self.update_active_layer_controls()

    def load_image(self) -> None:
        if self.input_loaded:
            choice = QMessageBox.question(
                self,
                "Replace Input Image",
                "Save the current active layer mask before replacing the input image?",
                (
                    QMessageBox.StandardButton.Save
                    | QMessageBox.StandardButton.Discard
                    | QMessageBox.StandardButton.Cancel
                ),
                QMessageBox.StandardButton.Save,
            )
            if choice == QMessageBox.StandardButton.Cancel:
                return
            if choice == QMessageBox.StandardButton.Save:
                try:
                    self.save_active_layer_mask()
                    self.save_layer_project_state()
                except OSError as error:
                    self.status_label.setText(f"Error: {error}")
                    return

        filename, _ = QFileDialog.getOpenFileName(
            self,
            "Load Image",
            "",
            "Images (*.png *.jpg *.jpeg *.bmp *.webp);;All Files (*)",
        )
        if not filename:
            return
        try:
            INPUT_PATH.parent.mkdir(exist_ok=True)
            shutil.copyfile(filename, INPUT_PATH)
            self.load_input_preview_and_project()
            self.status_label.setText("Image loaded. Layer project ready.")
        except (OSError, ValueError) as error:
            self.status_label.setText(f"Error: {error}")

    def load_input_preview_and_project(self) -> None:
        self.input_preview.set_image(INPUT_PATH)
        self.load_or_create_layer_project()
        self.load_active_layer_mask()
        self.input_preview.brush_size = self.brush_size_control.value()
        self.input_preview.brush_opacity = self.brush_opacity_control.value()
        self.input_preview.set_overlay_visible(self.show_mask_overlay_check.isChecked())
        self.input_preview.set_painting_enabled(
            self.enable_mask_painting_check.isChecked()
        )
        self.project_loaded = True
        self.set_input_loaded(True)

    def load_or_create_layer_project(self) -> None:
        with Image.open(INPUT_PATH) as image:
            image_size = image.size
        if PROJECT_PATH.is_file():
            self.layer_project = load_layer_project(PROJECT_PATH)
        else:
            self.layer_project = create_default_layer_project(
                INPUT_PATH,
                self.base_algorithm_combo.currentText(),
                self.override_algorithm_combo.currentText(),
                MASK_PATH,
            )
            save_layer_project(PROJECT_PATH, self.layer_project)
        resize_layer_masks(self.layer_project, image_size)
        if not self.layer_project["layers"]:
            self.layer_project["layers"].append(create_base_layer())
            layer = create_layer("Bayer Layer", "bayer", image_size, mask_fill=0)
            self.layer_project["layers"].append(layer_to_dict(layer))
        if self.active_layer_id not in {
            layer["id"] for layer in self.layer_project["layers"]
        }:
            algorithm_layers = [
                layer
                for layer in self.layer_project["layers"]
                if layer.get("type") == "algorithm"
            ]
            self.active_layer_id = (
                algorithm_layers[-1]["id"]
                if algorithm_layers
                else self.layer_project["layers"][0]["id"]
            )
        self.refresh_layers_table()

    def save_layer_project_state(self) -> None:
        if self.layer_project is not None:
            save_layer_project(PROJECT_PATH, self.layer_project)

    def active_layer(self) -> dict | None:
        if self.layer_project is None:
            return None
        for layer in self.layer_project["layers"]:
            if layer["id"] == self.active_layer_id:
                return layer
        return None

    def load_active_layer_mask(self) -> None:
        layer = self.active_layer()
        if layer is None:
            return
        if layer.get("type") == "base":
            self.input_preview.clear_mask()
            self.input_preview.update_overlay()
            self.active_layer_algorithm_combo.blockSignals(True)
            self.active_layer_algorithm_combo.setCurrentText("none")
            self.active_layer_algorithm_combo.blockSignals(False)
            self.active_layer_opacity_control.blockSignals(True)
            self.active_layer_opacity_control.setValue(1.0)
            self.active_layer_opacity_control.blockSignals(False)
            self.update_active_layer_controls()
            return
        self.input_preview.overlay_color = tuple(layer["overlay_color"])
        self.input_preview.load_mask(layer["mask_path"])
        self.input_preview.update_overlay()
        self.active_layer_algorithm_combo.blockSignals(True)
        self.active_layer_algorithm_combo.setCurrentText(layer["algorithm"])
        self.active_layer_algorithm_combo.blockSignals(False)
        self.active_layer_opacity_control.blockSignals(True)
        self.active_layer_opacity_control.setValue(float(layer.get("opacity", 1.0)))
        self.active_layer_opacity_control.blockSignals(False)
        self.update_active_layer_controls()

    def save_active_layer_mask(self) -> None:
        layer = self.active_layer()
        if layer is not None and layer.get("type") == "algorithm":
            self.input_preview.save_mask(layer["mask_path"])

    def active_layer_is_algorithm(self) -> bool:
        layer = self.active_layer()
        return layer is not None and layer.get("type") == "algorithm"

    def update_active_layer_controls(self) -> None:
        is_algorithm = self.active_layer_is_algorithm()
        image_loaded = self.input_loaded
        for widget in getattr(self, "mask_edit_controls", []):
            widget.setEnabled(image_loaded and is_algorithm)
        self.input_preview.set_painting_enabled(
            image_loaded
            and is_algorithm
            and self.enable_mask_painting_check.isChecked()
        )

    def refresh_layers_table(self) -> None:
        if self.layer_project is None:
            return
        self.refreshing_layers = True
        self.layers_table.setRowCount(len(self.layer_project["layers"]))
        for row, layer in enumerate(reversed(self.layer_project["layers"])):
            source_index = len(self.layer_project["layers"]) - 1 - row
            visible_item = QTableWidgetItem()
            flags = Qt.ItemFlag.ItemIsEnabled
            if layer.get("type") != "base":
                flags |= Qt.ItemFlag.ItemIsUserCheckable
            visible_item.setFlags(flags)
            visible_item.setCheckState(
                Qt.CheckState.Checked
                if layer.get("visible", True)
                else Qt.CheckState.Unchecked
            )
            visible_item.setData(Qt.ItemDataRole.UserRole, source_index)
            self.layers_table.setItem(row, 0, visible_item)
            layer_type = "Base" if layer.get("type") == "base" else "Algorithm"
            values = (
                layer["name"],
                layer_type,
                "None" if layer.get("type") == "base" else layer["algorithm"],
                f"{float(layer.get('opacity', 1.0)):.2f}",
                "Yes" if layer.get("locked", False) else "No",
                "yes" if layer["id"] == self.active_layer_id else "",
            )
            for column, value in enumerate(values, start=1):
                item = QTableWidgetItem(value)
                item.setFlags(item.flags() & ~Qt.ItemFlag.ItemIsEditable)
                item.setData(Qt.ItemDataRole.UserRole, source_index)
                self.layers_table.setItem(row, column, item)
            if layer["id"] == self.active_layer_id:
                self.layers_table.selectRow(row)
        self.refreshing_layers = False
        self.load_active_layer_mask()

    def load_mask(self) -> None:
        if not self.input_loaded:
            self.status_label.setText("Error: load an input image before loading a mask.")
            return
        if not self.active_layer_is_algorithm():
            self.status_label.setText("Select an algorithm layer to paint a mask.")
            return
        filename, _ = QFileDialog.getOpenFileName(
            self, "Load Mask", "", "PNG Images (*.png)"
        )
        if not filename:
            return
        try:
            layer = self.active_layer()
            if layer is None:
                self.status_label.setText("Error: no active layer")
                return
            shutil.copyfile(filename, layer["mask_path"])
            self.input_preview.load_mask(layer["mask_path"])
            self.status_label.setText(f"Mask loaded into active layer: {layer['name']}")
        except OSError as error:
            self.status_label.setText(f"Error: {error}")

    def show_mask_preview(self) -> None:
        if not self.input_loaded or not self.project_loaded:
            self.status_label.setText("Error: no active layer mask to preview.")
            return
        if not self.active_layer_is_algorithm():
            self.status_label.setText("Select an algorithm layer to paint a mask.")
            return
        layer = self.active_layer()
        if layer is None:
            self.status_label.setText("Error: no active layer mask to preview.")
            return
        try:
            self.input_preview.load_mask(layer["mask_path"])
            self.show_mask_overlay_check.setChecked(True)
            self.status_label.setText(f"Showing mask for active layer: {layer['name']}")
        except (OSError, ValueError) as error:
            self.status_label.setText(f"Error: {error}")

    def on_layer_item_changed(self, item: QTableWidgetItem) -> None:
        if self.refreshing_layers or self.layer_project is None or item.column() != 0:
            return
        source_index = item.data(Qt.ItemDataRole.UserRole)
        if self.layer_project["layers"][source_index].get("type") == "base":
            self.layer_project["layers"][source_index]["visible"] = True
            return
        self.layer_project["layers"][source_index]["visible"] = (
            item.checkState() == Qt.CheckState.Checked
        )
        self.save_layer_project_state()

    def on_layer_selection_changed(self) -> None:
        if self.refreshing_layers or self.layer_project is None:
            return
        selected = self.layers_table.selectionModel().selectedRows()
        if not selected:
            return
        self.save_active_layer_mask()
        row = selected[0].row()
        item = self.layers_table.item(row, 0)
        source_index = item.data(Qt.ItemDataRole.UserRole)
        self.active_layer_id = self.layer_project["layers"][source_index]["id"]
        self.refresh_layers_table()

    def add_layer(self) -> None:
        if self.layer_project is None or not INPUT_PATH.is_file():
            self.status_label.setText("Load an image to create layers.")
            return
        with Image.open(INPUT_PATH) as image:
            existing = [
                layer
                for layer in self.layer_project["layers"]
                if layer.get("type") == "algorithm"
            ]
            layer = create_layer(
                f"Algorithm Layer {len(existing) + 1}",
                self.base_algorithm_combo.currentText(),
                image.size,
                mask_fill=0,
            )
        self.save_active_layer_mask()
        self.layer_project["layers"].append(layer_to_dict(layer))
        self.active_layer_id = layer.id
        self.save_layer_project_state()
        self.refresh_layers_table()
        self.status_label.setText("Layer added")

    def delete_active_layer(self) -> None:
        if self.layer_project is None or self.active_layer_id is None:
            self.status_label.setText("Load an image to create layers.")
            return
        layer = self.active_layer()
        if layer is not None and (layer.get("type") == "base" or layer.get("locked", False)):
            self.status_label.setText("Base Image layer is locked and cannot be deleted.")
            return
        if len(self.layer_project["layers"]) <= 1:
            QMessageBox.warning(self, "Layers", "At least one layer is required.")
            return
        delete_layer(self.layer_project, self.active_layer_id)
        self.active_layer_id = self.layer_project["layers"][-1]["id"]
        self.save_layer_project_state()
        self.refresh_layers_table()
        self.status_label.setText("Layer deleted")

    def duplicate_active_layer(self) -> None:
        if self.layer_project is None or self.active_layer_id is None:
            self.status_label.setText("Load an image to create layers.")
            return
        if not self.active_layer_is_algorithm():
            self.status_label.setText("Base Image layer is locked and cannot be duplicated.")
            return
        self.save_active_layer_mask()
        duplicate = duplicate_layer(self.layer_project, self.active_layer_id)
        if duplicate is not None:
            self.active_layer_id = duplicate["id"]
            self.save_layer_project_state()
            self.refresh_layers_table()
            self.status_label.setText("Layer duplicated")

    def move_active_layer_up(self) -> None:
        if self.layer_project is None or self.active_layer_id is None:
            self.status_label.setText("Load an image to create layers.")
            return
        if not self.active_layer_is_algorithm():
            self.status_label.setText("Base Image layer is locked and cannot be moved.")
            return
        self.save_active_layer_mask()
        move_layer_up(self.layer_project, self.active_layer_id)
        self.save_layer_project_state()
        self.refresh_layers_table()

    def move_active_layer_down(self) -> None:
        if self.layer_project is None or self.active_layer_id is None:
            self.status_label.setText("Load an image to create layers.")
            return
        if not self.active_layer_is_algorithm():
            self.status_label.setText("Base Image layer is locked and cannot be moved.")
            return
        self.save_active_layer_mask()
        move_layer_down(self.layer_project, self.active_layer_id)
        self.save_layer_project_state()
        self.refresh_layers_table()

    def rename_active_layer(self) -> None:
        layer = self.active_layer()
        if layer is None:
            self.status_label.setText("Load an image to create layers.")
            return
        if layer.get("type") == "base" or layer.get("locked", False):
            self.status_label.setText("Base Image layer is locked and cannot be renamed.")
            return
        name, ok = QInputDialog.getText(self, "Rename Layer", "Layer name:", text=layer["name"])
        if ok and name.strip():
            layer["name"] = name.strip()
            self.save_layer_project_state()
            self.refresh_layers_table()

    def set_active_layer_algorithm(self, algorithm: str) -> None:
        layer = self.active_layer()
        if layer is None:
            return
        if layer.get("type") == "base" or layer.get("locked", False):
            self.active_layer_algorithm_combo.blockSignals(True)
            self.active_layer_algorithm_combo.setCurrentText("none")
            self.active_layer_algorithm_combo.blockSignals(False)
            self.status_label.setText("Base Image layer has no algorithm.")
            return
        if algorithm == "none":
            self.active_layer_algorithm_combo.blockSignals(True)
            self.active_layer_algorithm_combo.setCurrentText(layer["algorithm"])
            self.active_layer_algorithm_combo.blockSignals(False)
            self.status_label.setText("Algorithm layers must use bayer or floyd.")
            return
        layer["algorithm"] = algorithm
        self.save_layer_project_state()
        self.refresh_layers_table()

    def set_active_layer_opacity(self, opacity: float) -> None:
        layer = self.active_layer()
        if layer is None:
            return
        if layer.get("type") == "base" or layer.get("locked", False):
            self.active_layer_opacity_control.blockSignals(True)
            self.active_layer_opacity_control.setValue(1.0)
            self.active_layer_opacity_control.blockSignals(False)
            return
        layer["opacity"] = opacity
        self.save_layer_project_state()
        self.refresh_layers_table()

    def choose_active_overlay_color(self) -> None:
        layer = self.active_layer()
        if layer is None:
            return
        if layer.get("type") == "base" or layer.get("locked", False):
            self.status_label.setText("Base Image layer has no editable mask overlay.")
            return
        color = QColorDialog.getColor(QColor(*layer["overlay_color"]), self, "Overlay Color")
        if not color.isValid():
            return
        layer["overlay_color"] = [color.red(), color.green(), color.blue()]
        self.input_preview.overlay_color = tuple(layer["overlay_color"])
        self.input_preview.update_overlay()
        self.save_layer_project_state()
        self.refresh_layers_table()

    def set_mask_painting_enabled(self, enabled: bool) -> None:
        if enabled and not self.active_layer_is_algorithm():
            self.input_preview.set_painting_enabled(False)
            self.status_label.setText("Select an algorithm layer to paint a mask.")
            return
        self.input_preview.set_painting_enabled(enabled)
        self.status_label.setText("Mask painting enabled" if enabled else "Mask painting disabled")

    def set_mask_overlay_visible(self, visible: bool) -> None:
        self.input_preview.set_overlay_visible(visible)

    def set_brush_size(self, size: int) -> None:
        self.input_preview.brush_size = size

    def set_brush_opacity(self, opacity: float) -> None:
        self.input_preview.brush_opacity = opacity

    def set_mask_paint_mode(self) -> None:
        if self.paint_override_radio.isChecked():
            self.input_preview.paint_mode = "paint"
            self.status_label.setText("Painting override")
        else:
            self.input_preview.paint_mode = "erase"
            self.status_label.setText("Erasing override")

    def clear_mask(self) -> None:
        if not self.active_layer_is_algorithm():
            self.status_label.setText("Select an algorithm layer to paint a mask.")
            return
        self.input_preview.clear_mask()
        self.status_label.setText("Mask cleared")

    def invert_mask(self) -> None:
        if not self.active_layer_is_algorithm():
            self.status_label.setText("Select an algorithm layer to paint a mask.")
            return
        self.input_preview.invert_mask()
        self.status_label.setText("Mask inverted")

    def save_mask(self) -> None:
        try:
            layer = self.active_layer()
            if layer is None:
                self.status_label.setText("Error: no active layer")
                return
            if layer.get("type") != "algorithm":
                self.status_label.setText("Select an algorithm layer to paint a mask.")
                return
            self.input_preview.save_mask(layer["mask_path"])
            self.save_layer_project_state()
            self.status_label.setText(f"Mask saved to {layer['mask_path']}")
        except OSError as error:
            self.status_label.setText(f"Error: {error}")

    def reload_mask(self) -> None:
        try:
            layer = self.active_layer()
            if layer is None:
                self.status_label.setText("Error: no active layer")
                return
            if layer.get("type") != "algorithm":
                self.status_label.setText("Select an algorithm layer to paint a mask.")
                return
            self.input_preview.load_mask(layer["mask_path"])
            self.status_label.setText("Mask reloaded")
        except (OSError, ValueError) as error:
            self.status_label.setText(f"Error: {error}")

    def load_latest_output(self) -> None:
        output_path = LATEST_OUTPUT_DIR / "output.png"
        if not output_path.is_file():
            self.status_label.setText("Error: outputs/latest/output.png not found.")
            return
        try:
            self.output_preview.set_image(output_path)
            self.status_label.setText("Loaded latest output.")
        except (OSError, ValueError) as error:
            self.status_label.setText(f"Error: {error}")

    def open_palette_editor(self) -> None:
        selected_palette = self.palette_name_combo.currentText()
        dialog = CustomPaletteEditor(self)
        dialog.palettes_changed.connect(
            lambda: self.refresh_palette_presets(dialog.last_saved_palette or selected_palette)
        )
        dialog.exec()
        self.refresh_palette_presets(dialog.last_saved_palette or selected_palette)

    def refresh_palette_presets(self, preferred_palette: str | None = None) -> None:
        current = preferred_palette or self.palette_name_combo.currentText()
        names = list_palette_names()
        self.palette_name_combo.blockSignals(True)
        self.palette_name_combo.clear()
        self.palette_name_combo.addItems(names)
        if current in names:
            self.palette_name_combo.setCurrentText(current)
        else:
            self.palette_name_combo.setCurrentText("night_sunset")
        self.palette_name_combo.blockSignals(False)

    def refresh_settings_history_table(self) -> None:
        entries = list(reversed(load_settings_history()))
        self.settings_history_table.setRowCount(len(entries))
        for row, entry in enumerate(entries):
            settings = entry.get("settings", {})
            layers = settings.get("layers", [])
            values = (
                entry.get("timestamp", ""),
                entry.get("reason", ""),
                settings.get("palette_name", ""),
                str(settings.get("palette_size", "")),
                settings.get("final_output_mode", ""),
                f"{float(settings.get('brightness', 0.0)):.2f}",
                f"{float(settings.get('contrast', 0.0)):.2f}",
                f"{float(settings.get('gamma', 0.0)):.2f}",
                f"{float(settings.get('saturation', 0.0)):.2f}",
                str(len(layers)),
                entry.get("output_run_dir") or "",
            )
            for column, value in enumerate(values):
                item = QTableWidgetItem(value)
                item.setData(Qt.ItemDataRole.UserRole, entry.get("id"))
                self.settings_history_table.setItem(row, column, item)
        self.settings_history_table.resizeColumnsToContents()

    def selected_settings_history_entry_id(self) -> str | None:
        selected = self.settings_history_table.selectionModel().selectedRows()
        if not selected:
            return None
        item = self.settings_history_table.item(selected[0].row(), 0)
        if item is None:
            return None
        return item.data(Qt.ItemDataRole.UserRole)

    def reset_settings_to_defaults(self) -> None:
        choice = QMessageBox.question(
            self,
            "Reset Settings",
            (
                "Reset all settings to defaults? This will not delete images, "
                "masks, layers, custom palettes, or output history."
            ),
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
            QMessageBox.StandardButton.No,
        )
        if choice != QMessageBox.StandardButton.Yes:
            return
        reset_gui_to_defaults(self)
        save_settings_history_entry(
            collect_current_settings(self),
            "Reset Settings",
        )
        self.refresh_settings_history_table()
        self.status_label.setText("Settings reset to defaults.")

    def save_settings_snapshot(self) -> None:
        save_settings_history_entry(
            collect_current_settings(self),
            "Manual Snapshot",
        )
        self.refresh_settings_history_table()
        self.status_label.setText("Settings snapshot saved.")

    def restore_selected_settings_snapshot(self) -> None:
        entry_id = self.selected_settings_history_entry_id()
        if entry_id is None:
            self.status_label.setText("Select a settings history entry to restore.")
            return
        choice = QMessageBox.question(
            self,
            "Restore Settings",
            "Restore the selected settings snapshot? Processing will not run automatically.",
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
            QMessageBox.StandardButton.No,
        )
        if choice != QMessageBox.StandardButton.Yes:
            return
        try:
            restore_settings_history_entry(self, entry_id)
            self.status_label.setText(
                "Settings restored from snapshot. Click Run Processing to apply."
            )
        except ValueError as error:
            self.status_label.setText(f"Error: {error}")

    def delete_selected_settings_snapshot(self) -> None:
        entry_id = self.selected_settings_history_entry_id()
        if entry_id is None:
            self.status_label.setText("Select a settings history entry to delete.")
            return
        choice = QMessageBox.question(
            self,
            "Delete Settings Snapshot",
            "Delete the selected settings history entry? Output files will not be deleted.",
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
            QMessageBox.StandardButton.No,
        )
        if choice != QMessageBox.StandardButton.Yes:
            return
        delete_settings_history_entry(entry_id)
        self.refresh_settings_history_table()
        self.status_label.setText("Settings history entry deleted.")

    def clear_settings_history_entries(self) -> None:
        choice = QMessageBox.question(
            self,
            "Clear Settings History",
            (
                "Clear all settings history entries? This will not delete images, "
                "masks, or output history."
            ),
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
            QMessageBox.StandardButton.No,
        )
        if choice != QMessageBox.StandardButton.Yes:
            return
        clear_settings_history()
        self.refresh_settings_history_table()
        self.status_label.setText("Settings history cleared.")

    def run_processing(self) -> None:
        if self.processing_thread is not None:
            self.status_label.setText("Processing already running.")
            self.progress_label.setText("Processing already running.")
            self.progress_label.show()
            return
        if not INPUT_PATH.is_file():
            self.status_label.setText("Error: load an input image first.")
            return
        if self.layer_project is None:
            self.load_input_preview_and_project()
        base_algorithm = self.base_algorithm_combo.currentText()
        override_algorithm = self.override_algorithm_combo.currentText()
        floyd_strength = self.floyd_strength_control.value()
        bayer_strength = self.bayer_strength_control.value()
        mask_blur = self.mask_blur_control.value()
        brightness = self.brightness_control.value()
        contrast = self.contrast_control.value()
        gamma = self.gamma_control.value()
        saturation = self.saturation_control.value()
        palette_name = self.palette_name_combo.currentText()
        palette_size = self.palette_size_combo.currentData()
        final_output_mode = self.final_output_mode_combo.currentData()

        settings = {
            "base_algorithm": base_algorithm,
            "override_algorithm": override_algorithm,
            "final_output_mode": final_output_mode,
            "floyd_error_strength": floyd_strength,
            "bayer_strength": bayer_strength,
            "mask_blur_radius": mask_blur,
            "brightness": brightness,
            "contrast": contrast,
            "gamma": gamma,
            "saturation": saturation,
            "palette_name": palette_name,
            "palette_size": palette_size,
            "mask_saved_from_gui_painter": True,
            "mask_painter_brush_size": self.brush_size_control.value(),
            "mask_painter_brush_opacity": self.brush_opacity_control.value(),
            "mask_overlay_visible": self.show_mask_overlay_check.isChecked(),
        }

        try:
            self.save_active_layer_mask()
            self.save_layer_project_state()
        except OSError as error:
            self.status_label.setText(f"Error: {error}")
            return

        self.process_button.setEnabled(False)
        self.progress_bar.setValue(0)
        self.progress_bar.show()
        self.progress_label.setText("Processing: starting...")
        self.progress_label.show()
        self.status_label.setText("Processing started...")
        self.processing_thread = QThread(self)
        self.processing_worker = ProcessingWorker(settings)
        self.processing_worker.moveToThread(self.processing_thread)
        self.processing_thread.started.connect(self.processing_worker.run)
        self.processing_worker.progress.connect(self.on_processing_progress)
        self.processing_worker.finished.connect(self.on_processing_finished)
        self.processing_worker.error.connect(self.on_processing_error)
        self.processing_worker.finished.connect(self.processing_thread.quit)
        self.processing_worker.error.connect(self.processing_thread.quit)
        self.processing_thread.finished.connect(self.processing_worker.deleteLater)
        self.processing_thread.finished.connect(self.on_processing_thread_finished)
        self.processing_thread.start()

    @Slot(int, str)
    def on_processing_progress(self, percent: int, stage: str) -> None:
        percent = max(0, min(100, int(percent)))
        self.progress_bar.setValue(percent)
        self.progress_bar.show()
        self.progress_label.setText(f"Processing: {stage}")
        self.progress_label.show()
        self.status_label.setText(f"Processing: {stage}")

    @Slot(dict)
    def on_processing_finished(self, result: dict) -> None:
        self.progress_bar.setValue(100)
        self.progress_bar.show()
        self.progress_label.setText("Processing: Done")
        self.progress_label.show()
        try:
            self.output_preview.set_image(result["output_path"])
            save_settings_history_entry(
                collect_current_settings(self),
                "Run Processing",
                str(result.get("run_dir")) if result.get("run_dir") is not None else None,
            )
            self.refresh_settings_history_table()
            self.status_label.setText("Processing finished. Output preview updated.")
            QTimer.singleShot(2500, self.reset_completed_processing_progress)
        except (OSError, ValueError) as error:
            self.status_label.setText(f"Error: {error}")

    @Slot(str)
    def on_processing_error(self, message: str) -> None:
        self.status_label.setText(f"Error: {message}")
        self.progress_label.setText(f"Error: {message}")
        self.progress_label.show()

    @Slot()
    def on_processing_thread_finished(self) -> None:
        self.process_button.setEnabled(True)
        if self.processing_thread is not None:
            self.processing_thread.deleteLater()
        self.processing_thread = None
        self.processing_worker = None

    def reset_processing_progress(self) -> None:
        self.progress_bar.setValue(0)
        self.progress_bar.hide()
        self.progress_label.clear()
        self.progress_label.hide()

    def reset_completed_processing_progress(self) -> None:
        if self.processing_thread is None and self.progress_label.text() == "Processing: Done":
            self.reset_processing_progress()

    def open_outputs_folder(self) -> None:
        OUTPUT_DIR.mkdir(exist_ok=True)
        folder = RUNS_OUTPUT_DIR if RUNS_OUTPUT_DIR.is_dir() else OUTPUT_DIR
        if QDesktopServices.openUrl(QUrl.fromLocalFile(str(folder.resolve()))):
            self.status_label.setText(f"Opened: {folder}")
        else:
            self.status_label.setText("Error: could not open outputs folder")


def main() -> None:
    app = QApplication(sys.argv)
    window = DitterWindow()
    window.showMaximized()
    raise SystemExit(app.exec())


if __name__ == "__main__":
    main()
