"""
HDRI Light Rig Manager — PySide2 Panel for Houdini.

Docks inside Houdini as a Python Panel. Provides:
  - HDRI thumbnail browser with search
  - Live lighting controls (rotation, exposure, tint)
  - Preset save/load
  - Contact sheet rendering

Usage:
  Register as a Houdini Python Panel via the .pypanel file,
  or run standalone for testing outside Houdini.
"""

import os
import sys
import json

try:
    from PySide2 import QtWidgets, QtCore, QtGui
except ImportError:
    from PySide6 import QtWidgets, QtCore, QtGui

from .rig_controller import RigController
from .library import HDRILibrary
from .thumbnail_generator import generate_thumbnails_for_library
from .contact_sheet import ContactSheetGenerator


TOOL_DIR = os.path.abspath(
    os.path.join(os.path.dirname(__file__), "..", "..")
)
HDRI_LIBRARY_DIR = os.path.join(TOOL_DIR, "hdri_library")
PRESETS_DIR = os.path.join(TOOL_DIR, "presets")

ACCENT_COLOR = "#00d4ff"
BG_DARK = "#0d1117"
BG_MID = "#161b22"
BG_CARD = "#1c2028"
TEXT_PRIMARY = "#e6edf3"
TEXT_SECONDARY = "#8b949e"
BORDER_COLOR = "#30363d"


STYLESHEET = f"""
QWidget {{
    background-color: {BG_DARK};
    color: {TEXT_PRIMARY};
    font-family: "Outfit", "Segoe UI", sans-serif;
    font-size: 11px;
}}
QGroupBox {{
    background-color: {BG_MID};
    border: 1px solid {BORDER_COLOR};
    border-radius: 8px;
    margin-top: 14px;
    padding: 14px 10px 10px 10px;
    font-weight: 600;
    font-size: 11px;
    color: {ACCENT_COLOR};
}}
QGroupBox::title {{
    subcontrol-origin: margin;
    left: 12px;
    padding: 0 6px;
}}
QSlider::groove:horizontal {{
    height: 4px;
    background: {BORDER_COLOR};
    border-radius: 2px;
}}
QSlider::handle:horizontal {{
    width: 14px;
    height: 14px;
    margin: -5px 0;
    background: {ACCENT_COLOR};
    border-radius: 7px;
}}
QSlider::sub-page:horizontal {{
    background: {ACCENT_COLOR};
    border-radius: 2px;
}}
QPushButton {{
    background-color: {BG_CARD};
    border: 1px solid {BORDER_COLOR};
    border-radius: 6px;
    padding: 6px 14px;
    font-weight: 500;
    color: {TEXT_PRIMARY};
}}
QPushButton:hover {{
    border-color: {ACCENT_COLOR};
    background-color: #1f2937;
}}
QPushButton:pressed {{
    background-color: #0c4a6e;
}}
QPushButton#primaryBtn {{
    background-color: rgba(0, 212, 255, 0.15);
    border: 1px solid rgba(0, 212, 255, 0.4);
    color: {ACCENT_COLOR};
    font-weight: 600;
}}
QPushButton#primaryBtn:hover {{
    background-color: rgba(0, 212, 255, 0.25);
}}
QLineEdit {{
    background-color: {BG_CARD};
    border: 1px solid {BORDER_COLOR};
    border-radius: 6px;
    padding: 5px 10px;
    color: {TEXT_PRIMARY};
}}
QLineEdit:focus {{
    border-color: {ACCENT_COLOR};
}}
QLabel#sectionLabel {{
    font-size: 10px;
    font-weight: 600;
    letter-spacing: 1.5px;
    text-transform: uppercase;
    color: {ACCENT_COLOR};
    padding: 4px 0;
}}
QLabel#valueLabel {{
    font-family: "SF Mono", "Consolas", monospace;
    font-size: 10px;
    color: {TEXT_SECONDARY};
    min-width: 40px;
    text-align: right;
}}
QScrollArea {{
    border: none;
}}
QComboBox {{
    background-color: {BG_CARD};
    border: 1px solid {BORDER_COLOR};
    border-radius: 6px;
    padding: 4px 8px;
    color: {TEXT_PRIMARY};
}}
QProgressBar {{
    background-color: {BORDER_COLOR};
    border-radius: 3px;
    height: 6px;
    text-align: center;
}}
QProgressBar::chunk {{
    background-color: {ACCENT_COLOR};
    border-radius: 3px;
}}
"""


class HDRIManagerPanel(QtWidgets.QWidget):
    """Main panel widget — compose all sub-sections."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setWindowTitle("HDRI Light Rig Manager")
        self.setMinimumWidth(320)
        self.setStyleSheet(STYLESHEET)

        self.library = HDRILibrary(HDRI_LIBRARY_DIR)
        self.library.scan()

        self.rig = None
        self._init_rig()

        self.contact_gen = None

        self._build_ui()
        self._populate_hdri_grid()
        self._populate_presets()

    def _init_rig(self):
        """Try to find the HDA in the scene, or create standalone controller."""
        try:
            self.rig = RigController.find_in_scene()
        except RuntimeError:
            self.rig = RigController()

    def _build_ui(self):
        layout = QtWidgets.QVBoxLayout(self)
        layout.setContentsMargins(8, 8, 8, 8)
        layout.setSpacing(6)

        # --- Header ---
        header = QtWidgets.QHBoxLayout()
        title = QtWidgets.QLabel("HDRI LIGHT RIG")
        title.setStyleSheet(
            f"font-size: 13px; font-weight: 700; color: {ACCENT_COLOR}; "
            f"letter-spacing: 2px;"
        )
        header.addWidget(title)
        header.addStretch()

        refresh_btn = QtWidgets.QPushButton("Refresh")
        refresh_btn.setFixedWidth(60)
        refresh_btn.clicked.connect(self._refresh_library)
        header.addWidget(refresh_btn)

        layout.addLayout(header)

        # --- Scroll area for all content ---
        scroll = QtWidgets.QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setHorizontalScrollBarPolicy(QtCore.Qt.ScrollBarAlwaysOff)

        scroll_content = QtWidgets.QWidget()
        scroll_layout = QtWidgets.QVBoxLayout(scroll_content)
        scroll_layout.setContentsMargins(0, 0, 0, 0)
        scroll_layout.setSpacing(8)

        scroll_layout.addWidget(self._build_hdri_browser())
        scroll_layout.addWidget(self._build_controls())
        scroll_layout.addWidget(self._build_presets())
        scroll_layout.addWidget(self._build_render_section())
        scroll_layout.addStretch()

        scroll.setWidget(scroll_content)
        layout.addWidget(scroll)

    def _build_hdri_browser(self):
        """HDRI thumbnail grid with search."""
        group = QtWidgets.QGroupBox("HDRI LIBRARY")

        layout = QtWidgets.QVBoxLayout(group)

        # Search bar
        self.search_input = QtWidgets.QLineEdit()
        self.search_input.setPlaceholderText("Search HDRIs...")
        self.search_input.textChanged.connect(self._filter_hdri_grid)
        layout.addWidget(self.search_input)

        # Thumbnail grid
        self.hdri_grid_widget = QtWidgets.QWidget()
        self.hdri_grid_layout = QtWidgets.QGridLayout(self.hdri_grid_widget)
        self.hdri_grid_layout.setSpacing(6)
        layout.addWidget(self.hdri_grid_widget)

        # Info label
        self.hdri_count_label = QtWidgets.QLabel("")
        self.hdri_count_label.setStyleSheet(f"color: {TEXT_SECONDARY}; font-size: 10px;")
        layout.addWidget(self.hdri_count_label)

        return group

    def _build_controls(self):
        """HDRI rotation, exposure, tint sliders."""
        group = QtWidgets.QGroupBox("LIGHTING CONTROLS")
        layout = QtWidgets.QVBoxLayout(group)

        # Rotation
        self.rotation_slider, self.rotation_label = self._add_slider(
            layout, "Rotation", 0, 360, 0,
            self._on_rotation_changed, suffix="°"
        )

        # Exposure
        self.exposure_slider, self.exposure_label = self._add_slider(
            layout, "Exposure", -500, 500, 0,
            self._on_exposure_changed, scale=0.01, suffix=""
        )

        # Camera distance
        self.cam_dist_slider, self.cam_dist_label = self._add_slider(
            layout, "Camera Distance", 100, 2000, 500,
            self._on_cam_dist_changed, scale=0.01, suffix="m"
        )

        # Camera height
        self.cam_height_slider, self.cam_height_label = self._add_slider(
            layout, "Camera Height", 0, 500, 120,
            self._on_cam_height_changed, scale=0.01, suffix="m"
        )

        return group

    def _build_presets(self):
        """Preset save/load buttons."""
        group = QtWidgets.QGroupBox("PRESETS")
        layout = QtWidgets.QVBoxLayout(group)

        self.preset_combo = QtWidgets.QComboBox()
        self.preset_combo.setMinimumHeight(28)
        layout.addWidget(self.preset_combo)

        btn_row = QtWidgets.QHBoxLayout()

        load_btn = QtWidgets.QPushButton("Load")
        load_btn.clicked.connect(self._load_selected_preset)
        btn_row.addWidget(load_btn)

        save_btn = QtWidgets.QPushButton("Save Current...")
        save_btn.clicked.connect(self._save_preset)
        btn_row.addWidget(save_btn)

        layout.addLayout(btn_row)
        return group

    def _build_render_section(self):
        """Contact sheet and render buttons."""
        group = QtWidgets.QGroupBox("RENDER")
        layout = QtWidgets.QVBoxLayout(group)

        contact_btn = QtWidgets.QPushButton("Render Contact Sheet")
        contact_btn.setObjectName("primaryBtn")
        contact_btn.setMinimumHeight(36)
        contact_btn.clicked.connect(self._render_contact_sheet)
        layout.addWidget(contact_btn)

        self.progress_bar = QtWidgets.QProgressBar()
        self.progress_bar.setVisible(False)
        self.progress_bar.setTextVisible(False)
        self.progress_bar.setMinimumHeight(6)
        self.progress_bar.setMaximumHeight(6)
        layout.addWidget(self.progress_bar)

        self.progress_label = QtWidgets.QLabel("")
        self.progress_label.setStyleSheet(f"color: {TEXT_SECONDARY}; font-size: 10px;")
        self.progress_label.setVisible(False)
        layout.addWidget(self.progress_label)

        desc = QtWidgets.QLabel(
            "Renders asset under all HDRIs and outputs a comparison grid."
        )
        desc.setStyleSheet(f"color: {TEXT_SECONDARY}; font-size: 10px;")
        desc.setWordWrap(True)
        layout.addWidget(desc)

        return group

    # --- HDRI Grid ---

    def _populate_hdri_grid(self):
        """Fill the grid with HDRI thumbnail buttons."""
        self._clear_grid()

        generate_thumbnails_for_library(self.library)

        entries = self.library.get_entries()
        self.hdri_count_label.setText(f"{len(entries)} environment maps")

        columns = 3
        for i, entry in enumerate(entries):
            btn = self._create_hdri_button(entry)
            row = i // columns
            col = i % columns
            self.hdri_grid_layout.addWidget(btn, row, col)

    def _create_hdri_button(self, entry):
        """Create a clickable thumbnail button for an HDRI entry."""
        btn = QtWidgets.QPushButton()
        btn.setFixedSize(90, 60)
        btn.setToolTip(f"{entry.name}\n{entry.filename}\n{entry.size_mb} MB")
        btn.setCursor(QtCore.Qt.PointingHandCursor)
        btn.setProperty("hdri_path", entry.filepath)
        btn.setProperty("hdri_name", entry.name)

        if entry.thumbnail_path and os.path.exists(entry.thumbnail_path):
            btn.setStyleSheet(f"""
                QPushButton {{
                    border: 2px solid transparent;
                    border-radius: 6px;
                    background-image: url("{entry.thumbnail_path}");
                    background-position: center;
                    background-repeat: no-repeat;
                }}
                QPushButton:hover {{
                    border-color: {ACCENT_COLOR};
                }}
            """)
        else:
            btn.setText(entry.name[:8])
            btn.setStyleSheet(f"""
                QPushButton {{
                    border: 2px solid {BORDER_COLOR};
                    border-radius: 6px;
                    background-color: {BG_CARD};
                    font-size: 9px;
                    color: {TEXT_SECONDARY};
                }}
                QPushButton:hover {{
                    border-color: {ACCENT_COLOR};
                }}
            """)

        btn.clicked.connect(
            lambda checked=False, p=entry.filepath: self._select_hdri(p)
        )
        return btn

    def _filter_hdri_grid(self, text):
        """Filter HDRI grid based on search text."""
        self._clear_grid()
        entries = self.library.search(text)
        columns = 3
        for i, entry in enumerate(entries):
            btn = self._create_hdri_button(entry)
            self.hdri_grid_layout.addWidget(btn, i // columns, i % columns)

    def _clear_grid(self):
        while self.hdri_grid_layout.count():
            item = self.hdri_grid_layout.takeAt(0)
            widget = item.widget()
            if widget:
                widget.deleteLater()

    def _select_hdri(self, filepath):
        """Called when an HDRI thumbnail is clicked."""
        if self.rig:
            self.rig.set_hdri(filepath)

    def _refresh_library(self):
        self.library.scan()
        self._populate_hdri_grid()

    # --- Slider helpers ---

    def _add_slider(self, layout, label_text, min_val, max_val, default,
                    callback, scale=1.0, suffix=""):
        """Add a labeled slider row and return (slider, value_label)."""
        row = QtWidgets.QHBoxLayout()

        label = QtWidgets.QLabel(label_text)
        label.setFixedWidth(100)
        row.addWidget(label)

        slider = QtWidgets.QSlider(QtCore.Qt.Horizontal)
        slider.setMinimum(min_val)
        slider.setMaximum(max_val)
        slider.setValue(default)
        row.addWidget(slider)

        display_val = default * scale if scale != 1.0 else default
        value_label = QtWidgets.QLabel(f"{display_val:.1f}{suffix}")
        value_label.setObjectName("valueLabel")
        value_label.setFixedWidth(50)
        value_label.setAlignment(QtCore.Qt.AlignRight | QtCore.Qt.AlignVCenter)
        row.addWidget(value_label)

        def on_change(val):
            real_val = val * scale if scale != 1.0 else val
            value_label.setText(f"{real_val:.1f}{suffix}")
            callback(real_val)

        slider.valueChanged.connect(on_change)

        layout.addLayout(row)
        return slider, value_label

    # --- Slider callbacks ---

    def _on_rotation_changed(self, value):
        if self.rig:
            self.rig.set_hdri_rotation(value)

    def _on_exposure_changed(self, value):
        if self.rig:
            self.rig.set_hdri_exposure(value)

    def _on_cam_dist_changed(self, value):
        if self.rig:
            self.rig.set_camera_distance(value)

    def _on_cam_height_changed(self, value):
        if self.rig:
            self.rig.set_camera_height(value)

    # --- Presets ---

    def _populate_presets(self):
        self.preset_combo.clear()
        if not os.path.isdir(PRESETS_DIR):
            return

        for filename in sorted(os.listdir(PRESETS_DIR)):
            if filename.endswith(".json"):
                name = os.path.splitext(filename)[0].replace("_", " ").title()
                self.preset_combo.addItem(name, filename)

    def _load_selected_preset(self):
        if not self.rig:
            return
        filename = self.preset_combo.currentData()
        if not filename:
            return
        preset_path = os.path.join(PRESETS_DIR, filename)
        if os.path.exists(preset_path):
            self.rig.load_preset(preset_path)
            self._sync_sliders_from_rig()

    def _save_preset(self):
        if not self.rig:
            return
        name, ok = QtWidgets.QInputDialog.getText(
            self, "Save Preset", "Preset name:"
        )
        if ok and name:
            safe_name = name.lower().replace(" ", "_")
            preset_path = os.path.join(PRESETS_DIR, f"{safe_name}.json")
            self.rig.save_preset(preset_path)
            self._populate_presets()

    def _sync_sliders_from_rig(self):
        """Update slider positions to match rig state after loading a preset."""
        if not self.rig:
            return

        self.rotation_slider.blockSignals(True)
        self.rotation_slider.setValue(int(self.rig.get_hdri_rotation()))
        self.rotation_label.setText(f"{self.rig.get_hdri_rotation():.1f}°")
        self.rotation_slider.blockSignals(False)

        self.exposure_slider.blockSignals(True)
        self.exposure_slider.setValue(int(self.rig.get_hdri_exposure() * 100))
        self.exposure_label.setText(f"{self.rig.get_hdri_exposure():.1f}")
        self.exposure_slider.blockSignals(False)

        self.cam_dist_slider.blockSignals(True)
        self.cam_dist_slider.setValue(int(self.rig.get_camera_distance() * 100))
        self.cam_dist_label.setText(f"{self.rig.get_camera_distance():.1f}m")
        self.cam_dist_slider.blockSignals(False)

        self.cam_height_slider.blockSignals(True)
        self.cam_height_slider.setValue(int(self.rig.get_camera_height() * 100))
        self.cam_height_label.setText(f"{self.rig.get_camera_height():.1f}m")
        self.cam_height_slider.blockSignals(False)

    # --- Contact Sheet ---

    def _render_contact_sheet(self):
        if not self.rig:
            QtWidgets.QMessageBox.warning(
                self, "No Rig",
                "No Look Dev Light Rig found in the scene."
            )
            return

        if self.library.count() == 0:
            QtWidgets.QMessageBox.warning(
                self, "No HDRIs",
                f"No HDRI files found in:\n{HDRI_LIBRARY_DIR}\n\n"
                "Add .exr or .hdr files and click Refresh."
            )
            return

        self.contact_gen = ContactSheetGenerator(self.rig, self.library)

        self.progress_bar.setVisible(True)
        self.progress_label.setVisible(True)
        self.progress_bar.setMaximum(self.library.count())
        self.progress_bar.setValue(0)

        def progress_cb(current, total, name):
            self.progress_bar.setValue(current + 1)
            self.progress_label.setText(f"Rendering: {name} ({current+1}/{total})")
            QtWidgets.QApplication.processEvents()

        try:
            output_path = self.contact_gen.generate(
                progress_callback=progress_cb
            )
            self.progress_label.setText(f"Done: {output_path}")

            QtWidgets.QMessageBox.information(
                self, "Contact Sheet Complete",
                f"Saved to:\n{output_path}"
            )
        except Exception as e:
            QtWidgets.QMessageBox.critical(
                self, "Render Error", str(e)
            )
        finally:
            self.progress_bar.setVisible(False)


def create_panel():
    """Entry point for Houdini's Python Panel registration."""
    return HDRIManagerPanel()


if __name__ == "__main__":
    app = QtWidgets.QApplication(sys.argv)
    panel = HDRIManagerPanel()
    panel.resize(360, 800)
    panel.show()
    sys.exit(app.exec_())
