from __future__ import annotations

from pathlib import Path
from typing import Optional

import numpy as np
from PyQt6 import QtCore, QtGui, QtWidgets
try:
    import tifffile
except Exception:
    tifffile = None

from galvo_app.controller import GalvoController
from galvo_app.models import AppConfig, GalvoCalibration, ScanConfig
from galvo_app.presets import PresetManager
from galvo_app.wavelength import LLTFError, WavelengthController
from galvo_app.worker import AcquisitionWorker


class MainWindow(QtWidgets.QMainWindow):
    def __init__(self):
        super().__init__()
        self.setWindowTitle("Galvo Scan Controller (PyQt6 + NI-DAQmx)")
        self.resize(1250, 780)

        self.galvo = GalvoController()
        self.wavelength_controller = WavelengthController()
        self.preset_manager = PresetManager(Path.cwd() / "app_data")

        self.image_stack: Optional[np.ndarray] = None
        self.stack_wavelengths: list[float] = []
        self._thread: Optional[QtCore.QThread] = None
        self._worker: Optional[AcquisitionWorker] = None

        self._build_ui()
        self._apply_config(self.preset_manager.load_default_config())
        self._refresh_preset_combo()
        self._load_last_used_preset_if_available()

    def _build_ui(self) -> None:
        central = QtWidgets.QWidget()
        self.setCentralWidget(central)
        root = QtWidgets.QHBoxLayout(central)
        root.setContentsMargins(8, 8, 8, 8)

        left_panel = QtWidgets.QWidget()
        left_layout = QtWidgets.QVBoxLayout(left_panel)
        root.addWidget(left_panel, stretch=7)

        self.image_label = QtWidgets.QLabel("No image acquired yet")
        self.image_label.setMinimumSize(700, 600)
        self.image_label.setAlignment(QtCore.Qt.AlignmentFlag.AlignCenter)
        self.image_label.setStyleSheet("background:#111; color:#ddd; border:1px solid #333;")
        left_layout.addWidget(self.image_label, stretch=1)

        self.stack_slider = QtWidgets.QSlider(QtCore.Qt.Orientation.Horizontal)
        self.stack_slider.setMinimum(0)
        self.stack_slider.setMaximum(0)
        self.stack_slider.setEnabled(False)
        left_layout.addWidget(self.stack_slider)

        self.stack_wl_label = QtWidgets.QLabel("Wavelength: -")
        left_layout.addWidget(self.stack_wl_label)

        control_scroll = QtWidgets.QScrollArea()
        control_scroll.setWidgetResizable(True)
        root.addWidget(control_scroll, stretch=3)

        control_panel = QtWidgets.QWidget()
        control_scroll.setWidget(control_panel)
        right_col = QtWidgets.QVBoxLayout(control_panel)

        control_form_widget = QtWidgets.QWidget()
        control_layout = QtWidgets.QFormLayout(control_form_widget)
        right_col.addWidget(control_form_widget, stretch=1)

        self.device_edit = QtWidgets.QLineEdit("Dev1")
        control_layout.addRow("NI Device", self.device_edit)

        self.ao_x_edit = QtWidgets.QLineEdit("ao0")
        control_layout.addRow("AO X channel", self.ao_x_edit)

        self.ao_y_edit = QtWidgets.QLineEdit("ao1")
        control_layout.addRow("AO Y channel", self.ao_y_edit)

        self.ai_edit = QtWidgets.QLineEdit("ai0")
        control_layout.addRow("AI PMT channel", self.ai_edit)

        self.ao_min_spin = QtWidgets.QDoubleSpinBox()
        self.ao_min_spin.setRange(-20.0, 20.0)
        self.ao_min_spin.setValue(-10.0)
        self.ao_min_spin.setDecimals(3)
        self.ao_min_spin.setSuffix(" V")
        control_layout.addRow("AO min limit", self.ao_min_spin)

        self.ao_max_spin = QtWidgets.QDoubleSpinBox()
        self.ao_max_spin.setRange(-20.0, 20.0)
        self.ao_max_spin.setValue(10.0)
        self.ao_max_spin.setDecimals(3)
        self.ao_max_spin.setSuffix(" V")
        control_layout.addRow("AO max limit", self.ao_max_spin)

        self.wavelength_backend_combo = QtWidgets.QComboBox()
        self.wavelength_backend_combo.addItems(["mock", "lltf_sdk"])
        control_layout.addRow("Wavelength backend", self.wavelength_backend_combo)

        self.lltf_dll_edit = QtWidgets.QLineEdit()
        self.lltf_dll_edit.setPlaceholderText("Path to PE_Filter DLL")
        control_layout.addRow("LLTF SDK DLL", self.lltf_dll_edit)

        self.lltf_config_edit = QtWidgets.QLineEdit()
        self.lltf_config_edit.setPlaceholderText("Path to M00001####.xml")
        control_layout.addRow("LLTF config XML", self.lltf_config_edit)

        self.lltf_system_edit = QtWidgets.QLineEdit()
        self.lltf_system_edit.setPlaceholderText("Optional; leave empty to auto-select first")
        control_layout.addRow("LLTF system name", self.lltf_system_edit)

        self.nx_spin = QtWidgets.QSpinBox()
        self.nx_spin.setRange(8, 4096)
        self.nx_spin.setValue(256)
        control_layout.addRow("Points X", self.nx_spin)

        self.ny_spin = QtWidgets.QSpinBox()
        self.ny_spin.setRange(8, 4096)
        self.ny_spin.setValue(256)
        control_layout.addRow("Points Y", self.ny_spin)

        self.width_spin = QtWidgets.QDoubleSpinBox()
        self.width_spin.setRange(0.1, 40.0)
        self.width_spin.setValue(10.0)
        self.width_spin.setDecimals(2)
        self.width_spin.setSuffix(" deg")
        control_layout.addRow("Width", self.width_spin)

        self.height_spin = QtWidgets.QDoubleSpinBox()
        self.height_spin.setRange(0.1, 40.0)
        self.height_spin.setValue(10.0)
        self.height_spin.setDecimals(2)
        self.height_spin.setSuffix(" deg")
        control_layout.addRow("Height", self.height_spin)

        self.sample_rate_spin = QtWidgets.QDoubleSpinBox()
        self.sample_rate_spin.setRange(100.0, 2_000_000.0)
        self.sample_rate_spin.setValue(50_000.0)
        self.sample_rate_spin.setDecimals(0)
        self.sample_rate_spin.setSuffix(" Hz")
        control_layout.addRow("AO/AI Rate", self.sample_rate_spin)

        self.x_deg_per_v_spin = QtWidgets.QDoubleSpinBox()
        self.x_deg_per_v_spin.setRange(0.1, 20.0)
        self.x_deg_per_v_spin.setDecimals(4)
        self.x_deg_per_v_spin.setValue(2.0)
        control_layout.addRow("X deg/V", self.x_deg_per_v_spin)

        self.y_deg_per_v_spin = QtWidgets.QDoubleSpinBox()
        self.y_deg_per_v_spin.setRange(0.1, 20.0)
        self.y_deg_per_v_spin.setDecimals(4)
        self.y_deg_per_v_spin.setValue(2.0)
        control_layout.addRow("Y deg/V", self.y_deg_per_v_spin)

        self.x_offset_spin = QtWidgets.QDoubleSpinBox()
        self.x_offset_spin.setRange(-10.0, 10.0)
        self.x_offset_spin.setDecimals(4)
        control_layout.addRow("X offset (V)", self.x_offset_spin)

        self.y_offset_spin = QtWidgets.QDoubleSpinBox()
        self.y_offset_spin.setRange(-10.0, 10.0)
        self.y_offset_spin.setDecimals(4)
        control_layout.addRow("Y offset (V)", self.y_offset_spin)

        self.single_or_sweep = QtWidgets.QComboBox()
        self.single_or_sweep.addItems(["Single image", "Wavelength sweep"])
        control_layout.addRow("Mode", self.single_or_sweep)

        self.wl_min_spin = QtWidgets.QSpinBox()
        self.wl_min_spin.setRange(400, 900)
        self.wl_min_spin.setValue(500)
        control_layout.addRow("Wavelength min", self.wl_min_spin)

        self.wl_max_spin = QtWidgets.QSpinBox()
        self.wl_max_spin.setRange(400, 900)
        self.wl_max_spin.setValue(700)
        control_layout.addRow("Wavelength max", self.wl_max_spin)

        self.wl_step_spin = QtWidgets.QSpinBox()
        self.wl_step_spin.setRange(1, 100)
        self.wl_step_spin.setValue(10)
        self.wl_step_spin.setSuffix(" nm")
        control_layout.addRow("Wavelength step", self.wl_step_spin)

        self.preset_combo = QtWidgets.QComboBox()
        control_layout.addRow("Available presets", self.preset_combo)

        self.preset_name_edit = QtWidgets.QLineEdit()
        self.preset_name_edit.setPlaceholderText("example: fast_preview")
        control_layout.addRow("Preset name", self.preset_name_edit)

        self.save_preset_btn = QtWidgets.QPushButton("Save preset")
        self.load_preset_btn = QtWidgets.QPushButton("Load selected preset")
        self.delete_preset_btn = QtWidgets.QPushButton("Delete selected preset")
        preset_btn_row = QtWidgets.QHBoxLayout()
        preset_btn_row.addWidget(self.save_preset_btn)
        preset_btn_row.addWidget(self.load_preset_btn)
        preset_btn_row.addWidget(self.delete_preset_btn)
        control_layout.addRow(preset_btn_row)

        self.status_label = QtWidgets.QLabel("Idle.")
        control_layout.addRow("Status", self.status_label)
        right_col.addStretch(1)

        self.save_image_btn = QtWidgets.QPushButton("Save TIFF")
        self.start_btn = QtWidgets.QPushButton("Start")
        self.stop_btn = QtWidgets.QPushButton("Stop")
        self.stop_btn.setEnabled(False)
        button_row = QtWidgets.QHBoxLayout()
        button_row.addWidget(self.save_image_btn)
        button_row.addWidget(self.start_btn)
        button_row.addWidget(self.stop_btn)
        right_col.addLayout(button_row)

        self.start_btn.clicked.connect(self.start_acquisition)
        self.stop_btn.clicked.connect(self.stop_acquisition)
        self.save_image_btn.clicked.connect(self.save_image_tiff)
        self.stack_slider.valueChanged.connect(self.on_stack_slider_changed)
        self.save_preset_btn.clicked.connect(self.save_preset)
        self.load_preset_btn.clicked.connect(self.load_selected_preset)
        self.delete_preset_btn.clicked.connect(self.delete_selected_preset)

    def _refresh_preset_combo(self) -> None:
        previous = self.preset_combo.currentText().strip()
        self.preset_combo.clear()
        presets = self.preset_manager.list_presets()
        if presets:
            self.preset_combo.addItems(presets)
        else:
            self.preset_combo.addItem("(none)")
            self.preset_combo.setEnabled(False)
            return
        self.preset_combo.setEnabled(True)
        idx = self.preset_combo.findText(previous)
        if idx >= 0:
            self.preset_combo.setCurrentIndex(idx)

    def _load_last_used_preset_if_available(self) -> None:
        cfg = self.preset_manager.load_default_config()
        last = cfg.last_preset.strip()
        if not last:
            return
        if last not in self.preset_manager.list_presets():
            return
        preset_cfg = self.preset_manager.load_preset(last)
        preset_cfg.last_preset = last
        self._apply_config(preset_cfg)
        idx = self.preset_combo.findText(last)
        if idx >= 0:
            self.preset_combo.setCurrentIndex(idx)
        self.status_label.setText(f"Auto-loaded preset: preset_{last}.json")

    def _build_config_from_ui(self) -> AppConfig:
        return AppConfig(
            device_name=self.device_edit.text().strip() or "Dev1",
            ao_x=self.ao_x_edit.text().strip() or "ao0",
            ao_y=self.ao_y_edit.text().strip() or "ao1",
            ai_signal=self.ai_edit.text().strip() or "ai0",
            ao_min_volt=float(self.ao_min_spin.value()),
            ao_max_volt=float(self.ao_max_spin.value()),
            wavelength_backend=self.wavelength_backend_combo.currentText(),
            lltf_dll_path=self.lltf_dll_edit.text().strip(),
            lltf_config_file=self.lltf_config_edit.text().strip(),
            lltf_system_name=self.lltf_system_edit.text().strip(),
            mode=self.single_or_sweep.currentText(),
            wl_min_nm=int(self.wl_min_spin.value()),
            wl_max_nm=int(self.wl_max_spin.value()),
            wl_step_nm=int(self.wl_step_spin.value()),
            last_preset=self.preset_combo.currentText().strip() if self.preset_combo.isEnabled() else "",
            scan=ScanConfig(
                n_x=int(self.nx_spin.value()),
                n_y=int(self.ny_spin.value()),
                width_deg=float(self.width_spin.value()),
                height_deg=float(self.height_spin.value()),
                sample_rate_hz=float(self.sample_rate_spin.value()),
            ),
            calibration=GalvoCalibration(
                x_deg_per_volt=float(self.x_deg_per_v_spin.value()),
                y_deg_per_volt=float(self.y_deg_per_v_spin.value()),
                x_offset_volt=float(self.x_offset_spin.value()),
                y_offset_volt=float(self.y_offset_spin.value()),
            ),
        )

    def _apply_config(self, cfg: AppConfig) -> None:
        self.device_edit.setText(cfg.device_name)
        self.ao_x_edit.setText(cfg.ao_x)
        self.ao_y_edit.setText(cfg.ao_y)
        self.ai_edit.setText(cfg.ai_signal)
        self.ao_min_spin.setValue(cfg.ao_min_volt)
        self.ao_max_spin.setValue(cfg.ao_max_volt)
        backend_idx = self.wavelength_backend_combo.findText(cfg.wavelength_backend)
        self.wavelength_backend_combo.setCurrentIndex(backend_idx if backend_idx >= 0 else 0)
        self.lltf_dll_edit.setText(cfg.lltf_dll_path)
        self.lltf_config_edit.setText(cfg.lltf_config_file)
        self.lltf_system_edit.setText(cfg.lltf_system_name)
        mode_idx = self.single_or_sweep.findText(cfg.mode)
        self.single_or_sweep.setCurrentIndex(mode_idx if mode_idx >= 0 else 0)
        self.wl_min_spin.setValue(cfg.wl_min_nm)
        self.wl_max_spin.setValue(cfg.wl_max_nm)
        self.wl_step_spin.setValue(cfg.wl_step_nm)

        self.nx_spin.setValue(cfg.scan.n_x)
        self.ny_spin.setValue(cfg.scan.n_y)
        self.width_spin.setValue(cfg.scan.width_deg)
        self.height_spin.setValue(cfg.scan.height_deg)
        self.sample_rate_spin.setValue(cfg.scan.sample_rate_hz)

        self.x_deg_per_v_spin.setValue(cfg.calibration.x_deg_per_volt)
        self.y_deg_per_v_spin.setValue(cfg.calibration.y_deg_per_volt)
        self.x_offset_spin.setValue(cfg.calibration.x_offset_volt)
        self.y_offset_spin.setValue(cfg.calibration.y_offset_volt)

    def _make_scan_config(self) -> ScanConfig:
        cfg = self._build_config_from_ui()
        self._configure_wavelength_controller(cfg)
        self.galvo.device_name = cfg.device_name
        self.galvo.ao_x = cfg.ao_x
        self.galvo.ao_y = cfg.ao_y
        self.galvo.ai_signal = cfg.ai_signal
        low = min(cfg.ao_min_volt, cfg.ao_max_volt)
        high = max(cfg.ao_min_volt, cfg.ao_max_volt)
        self.galvo.ao_min_volt = low
        self.galvo.ao_max_volt = high
        self.galvo.calibration = cfg.calibration
        if cfg.ao_min_volt > cfg.ao_max_volt:
            self.ao_min_spin.setValue(low)
            self.ao_max_spin.setValue(high)
        return cfg.scan

    def _configure_wavelength_controller(self, cfg: AppConfig) -> None:
        if hasattr(self.wavelength_controller, "close"):
            self.wavelength_controller.close()
        self.wavelength_controller = WavelengthController(
            backend=cfg.wavelength_backend,
            lltf_dll_path=cfg.lltf_dll_path,
            lltf_config_file=cfg.lltf_config_file,
            lltf_system_name=cfg.lltf_system_name,
        )

    def _build_wavelength_list(self) -> list[float]:
        wl_min = int(self.wl_min_spin.value())
        wl_max = int(self.wl_max_spin.value())
        wl_step = int(self.wl_step_spin.value())
        if wl_max < wl_min:
            wl_min, wl_max = wl_max, wl_min
        return [float(v) for v in range(wl_min, wl_max + 1, wl_step)]

    @QtCore.pyqtSlot()
    def save_preset(self) -> None:
        raw_name = self.preset_name_edit.text().strip()
        if not raw_name:
            QtWidgets.QMessageBox.information(self, "Preset", "Please provide a preset name.")
            return
        cfg = self._build_config_from_ui()
        saved_name = self.preset_manager.save_preset(raw_name, cfg)
        cfg.last_preset = saved_name
        self.preset_manager.save_default_config(cfg)
        self._refresh_preset_combo()
        idx = self.preset_combo.findText(saved_name)
        if idx >= 0:
            self.preset_combo.setCurrentIndex(idx)
        self.status_label.setText(f"Saved preset: preset_{saved_name}.json")

    @QtCore.pyqtSlot()
    def load_selected_preset(self) -> None:
        if not self.preset_combo.isEnabled():
            return
        selected = self.preset_combo.currentText().strip()
        if not selected or selected == "(none)":
            return
        cfg = self.preset_manager.load_preset(selected)
        cfg.last_preset = selected
        self._apply_config(cfg)
        self.preset_manager.save_default_config(cfg)
        self.status_label.setText(f"Loaded preset: preset_{selected}.json")

    @QtCore.pyqtSlot()
    def delete_selected_preset(self) -> None:
        if not self.preset_combo.isEnabled():
            return
        selected = self.preset_combo.currentText().strip()
        if not selected or selected == "(none)":
            return
        response = QtWidgets.QMessageBox.question(
            self,
            "Delete Preset",
            f"Delete preset_{selected}.json?",
            QtWidgets.QMessageBox.StandardButton.Yes | QtWidgets.QMessageBox.StandardButton.No,
            QtWidgets.QMessageBox.StandardButton.No,
        )
        if response != QtWidgets.QMessageBox.StandardButton.Yes:
            return
        deleted = self.preset_manager.delete_preset(selected)
        self._refresh_preset_combo()
        cfg = self._build_config_from_ui()
        if cfg.last_preset == selected:
            cfg.last_preset = self.preset_combo.currentText().strip() if self.preset_combo.isEnabled() else ""
        self.preset_manager.save_default_config(cfg)
        if deleted:
            self.status_label.setText(f"Deleted preset: preset_{selected}.json")
        else:
            self.status_label.setText("Preset not found on disk.")

    @QtCore.pyqtSlot()
    def start_acquisition(self) -> None:
        if self._thread is not None:
            return
        try:
            cfg_for_validation = self._build_config_from_ui()
            self._configure_wavelength_controller(cfg_for_validation)
        except LLTFError as exc:
            QtWidgets.QMessageBox.critical(self, "Wavelength Controller Error", str(exc))
            return
        self.preset_manager.save_default_config(self._build_config_from_ui())
        scan_cfg = self._make_scan_config()
        mode = self.single_or_sweep.currentText()
        sweep_wavelengths = self._build_wavelength_list() if mode == "Wavelength sweep" else []

        self._thread = QtCore.QThread(self)
        self._worker = AcquisitionWorker(
            galvo=self.galvo,
            wavelength_controller=self.wavelength_controller,
            cfg=scan_cfg,
            sweep_wavelengths=sweep_wavelengths,
        )
        self._worker.moveToThread(self._thread)
        self._thread.started.connect(self._worker.run)
        self._worker.progress.connect(self.status_label.setText)
        self._worker.image_ready.connect(self.on_single_image_ready)
        self._worker.stack_ready.connect(self.on_stack_ready)
        self._worker.error.connect(self.on_error)
        self._worker.finished.connect(self.on_worker_finished)
        self._worker.finished.connect(self._thread.quit)
        self._thread.finished.connect(self._thread.deleteLater)

        self.start_btn.setEnabled(False)
        self.stop_btn.setEnabled(True)
        self._thread.start()

    @QtCore.pyqtSlot()
    def stop_acquisition(self) -> None:
        self.galvo.stop()
        self.status_label.setText("Stop requested...")

    @QtCore.pyqtSlot(object, object)
    def on_single_image_ready(self, image: np.ndarray, _: object) -> None:
        self.image_stack = image[np.newaxis, ...]
        self.stack_wavelengths = []
        self.stack_slider.setEnabled(True)
        self.stack_slider.setMinimum(0)
        self.stack_slider.setMaximum(0)
        self.stack_slider.setValue(0)
        self.stack_wl_label.setText("Wavelength: -")
        self._set_image(image)

    @QtCore.pyqtSlot(object, object)
    def on_stack_ready(self, stack: np.ndarray, wavelengths: list[float]) -> None:
        self.image_stack = stack
        self.stack_wavelengths = wavelengths
        if stack.shape[0] == 0:
            self.stack_slider.setEnabled(False)
            self.stack_wl_label.setText("Wavelength: -")
            self.image_label.setText("No frames captured")
            return

        self.stack_slider.setEnabled(True)
        self.stack_slider.setMinimum(0)
        self.stack_slider.setMaximum(stack.shape[0] - 1)
        self.stack_slider.setValue(0)
        self.on_stack_slider_changed(0)

    @QtCore.pyqtSlot(int)
    def on_stack_slider_changed(self, idx: int) -> None:
        if self.image_stack is None or self.image_stack.ndim != 3:
            return
        idx = max(0, min(idx, self.image_stack.shape[0] - 1))
        image = self.image_stack[idx]
        self._set_image(image)
        if idx < len(self.stack_wavelengths):
            self.stack_wl_label.setText(f"Wavelength: {self.stack_wavelengths[idx]:.0f} nm")
        else:
            self.stack_wl_label.setText("Wavelength: -")

    @QtCore.pyqtSlot(str)
    def on_error(self, message: str) -> None:
        QtWidgets.QMessageBox.critical(self, "Acquisition Error", message)
        self.status_label.setText("Error.")

    @QtCore.pyqtSlot()
    def on_worker_finished(self) -> None:
        self.start_btn.setEnabled(True)
        self.stop_btn.setEnabled(False)
        self._worker = None
        self._thread = None

    @QtCore.pyqtSlot()
    def save_image_tiff(self) -> None:
        if self.image_stack is None or self.image_stack.size == 0:
            QtWidgets.QMessageBox.information(self, "Save TIFF", "No image data to save yet.")
            return
        if tifffile is None:
            QtWidgets.QMessageBox.critical(
                self, "Save TIFF", "The tifffile package is not installed. Please update the conda environment."
            )
            return

        is_stack = self.image_stack.ndim == 3 and self.image_stack.shape[0] > 1
        default_name = "multispectral_stack.tiff" if is_stack else "image.tiff"
        file_path, _ = QtWidgets.QFileDialog.getSaveFileName(
            self, "Save TIFF", str(Path.cwd() / default_name), "TIFF files (*.tif *.tiff)"
        )
        if not file_path:
            return

        target = Path(file_path)
        if target.suffix.lower() not in {".tif", ".tiff"}:
            target = target.with_suffix(".tiff")

        try:
            if is_stack:
                metadata = {}
                if self.stack_wavelengths:
                    metadata["wavelengths_nm"] = [float(v) for v in self.stack_wavelengths]
                tifffile.imwrite(str(target), self.image_stack.astype(np.float32), metadata=metadata)
            else:
                tifffile.imwrite(str(target), self.image_stack[0].astype(np.float32))
            self.status_label.setText(f"Saved TIFF: {target.name}")
        except Exception as exc:
            QtWidgets.QMessageBox.critical(self, "Save TIFF", f"Failed to save TIFF: {exc}")

    def _set_image(self, image: np.ndarray) -> None:
        arr = np.asarray(image, dtype=np.float64)
        if arr.size == 0:
            self.image_label.setText("Empty image")
            return
        low = float(np.percentile(arr, 1))
        high = float(np.percentile(arr, 99))
        if high <= low:
            high = low + 1e-9
        arr = np.clip((arr - low) / (high - low), 0.0, 1.0)
        img8 = (arr * 255.0).astype(np.uint8)
        h, w = img8.shape
        qimage = QtGui.QImage(img8.data, w, h, w, QtGui.QImage.Format.Format_Grayscale8)
        pix = QtGui.QPixmap.fromImage(qimage.copy())
        self.image_label.setPixmap(
            pix.scaled(
                self.image_label.size(),
                QtCore.Qt.AspectRatioMode.KeepAspectRatio,
                QtCore.Qt.TransformationMode.SmoothTransformation,
            )
        )

    def resizeEvent(self, event: QtGui.QResizeEvent) -> None:
        super().resizeEvent(event)
        if self.image_stack is None:
            return
        if self.image_stack.ndim == 3 and self.image_stack.shape[0] > 0:
            idx = self.stack_slider.value() if self.stack_slider.isEnabled() else 0
            self._set_image(self.image_stack[idx])

    def closeEvent(self, event: QtGui.QCloseEvent) -> None:
        if hasattr(self.wavelength_controller, "close"):
            self.wavelength_controller.close()
        super().closeEvent(event)

