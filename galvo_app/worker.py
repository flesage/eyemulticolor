from __future__ import annotations

from typing import Optional

from PyQt6 import QtCore

from galvo_app.controller import GalvoController
from galvo_app.models import ScanConfig
from galvo_app.wavelength import WavelengthController


class AcquisitionWorker(QtCore.QObject):
    image_ready = QtCore.pyqtSignal(object, object)  # image2d, wavelength_nm
    stack_ready = QtCore.pyqtSignal(object, object)  # stack3d, wavelength_list
    progress = QtCore.pyqtSignal(str)
    finished = QtCore.pyqtSignal()
    error = QtCore.pyqtSignal(str)

    def __init__(
        self,
        galvo: GalvoController,
        wavelength_controller: WavelengthController,
        cfg: ScanConfig,
        sweep_wavelengths: Optional[list[float]] = None,
    ):
        super().__init__()
        self.galvo = galvo
        self.wavelength_controller = wavelength_controller
        self.cfg = cfg
        self.sweep_wavelengths = sweep_wavelengths or []

    @QtCore.pyqtSlot()
    def run(self) -> None:
        try:
            self.galvo.clear_stop()
            if self.sweep_wavelengths:
                self.progress.emit("Running wavelength sweep...")
                stack = self.galvo.acquire_wavelength_stack(
                    self.cfg, self.sweep_wavelengths, self.wavelength_controller
                )
                self.stack_ready.emit(stack, self.sweep_wavelengths[: stack.shape[0]])
            else:
                self.progress.emit("Acquiring single image...")
                image = self.galvo.acquire_image(self.cfg)
                self.image_ready.emit(image, None)
            self.progress.emit("Acquisition finished.")
        except Exception as exc:
            self.error.emit(str(exc))
        finally:
            self.finished.emit()

