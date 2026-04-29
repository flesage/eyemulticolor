from __future__ import annotations

from threading import Event
from typing import Optional

import numpy as np

from galvo_app.models import GalvoCalibration, ScanConfig
from galvo_app.wavelength import WavelengthController

try:
    import nidaqmx  # type: ignore[reportMissingImports]
    from nidaqmx.constants import AcquisitionType  # type: ignore[reportMissingImports]
    from nidaqmx.stream_writers import AnalogMultiChannelWriter  # type: ignore[reportMissingImports]

    HAS_NIDAQMX = True
except Exception:
    HAS_NIDAQMX = False


class GalvoController:
    """DAQ-facing class for galvo scan waveform generation and synchronized AI readout."""

    def __init__(
        self,
        device_name: str = "Dev1",
        ao_x: str = "ao0",
        ao_y: str = "ao1",
        ai_signal: str = "ai0",
        ao_min_volt: float = -10.0,
        ao_max_volt: float = 10.0,
        calibration: Optional[GalvoCalibration] = None,
    ):
        self.device_name = device_name
        self.ao_x = ao_x
        self.ao_y = ao_y
        self.ai_signal = ai_signal
        self.ao_min_volt = ao_min_volt
        self.ao_max_volt = ao_max_volt
        self.calibration = calibration or GalvoCalibration()
        self.stop_event = Event()
        self._active_tasks: list = []

    def stop(self) -> None:
        self.stop_event.set()
        for task in self._active_tasks:
            try:
                task.stop()
            except Exception:
                pass

    def clear_stop(self) -> None:
        self.stop_event.clear()

    def _build_raster_angles(self, cfg: ScanConfig) -> tuple[np.ndarray, np.ndarray]:
        x_line = np.linspace(-cfg.width_deg / 2.0, cfg.width_deg / 2.0, cfg.n_x, dtype=np.float64)
        y_line = np.linspace(-cfg.height_deg / 2.0, cfg.height_deg / 2.0, cfg.n_y, dtype=np.float64)
        x_angles = np.tile(x_line, cfg.n_y)
        y_angles = np.repeat(y_line, cfg.n_x)
        return x_angles, y_angles

    def acquire_image(self, cfg: ScanConfig, wavelength_nm: Optional[float] = None) -> np.ndarray:
        n_samples = cfg.n_x * cfg.n_y
        x_angles, y_angles = self._build_raster_angles(cfg)
        x_volts = (x_angles / self.calibration.x_deg_per_volt) + self.calibration.x_offset_volt
        y_volts = (y_angles / self.calibration.y_deg_per_volt) + self.calibration.y_offset_volt
        x_volts = np.clip(x_volts, self.ao_min_volt, self.ao_max_volt)
        y_volts = np.clip(y_volts, self.ao_min_volt, self.ao_max_volt)
        ao_matrix = np.vstack([x_volts, y_volts])

        if not HAS_NIDAQMX:
            return self._simulate_image(cfg, wavelength_nm)

        timeout_s = max(5.0, n_samples / cfg.sample_rate_hz + 2.0)
        self._active_tasks = []
        try:
            with nidaqmx.Task() as ao_task, nidaqmx.Task() as ai_task:
                self._active_tasks = [ao_task, ai_task]

                ao_task.ao_channels.add_ao_voltage_chan(
                    f"{self.device_name}/{self.ao_x}", min_val=self.ao_min_volt, max_val=self.ao_max_volt
                )
                ao_task.ao_channels.add_ao_voltage_chan(
                    f"{self.device_name}/{self.ao_y}", min_val=self.ao_min_volt, max_val=self.ao_max_volt
                )
                ao_task.timing.cfg_samp_clk_timing(
                    rate=cfg.sample_rate_hz,
                    sample_mode=AcquisitionType.FINITE,
                    samps_per_chan=n_samples,
                )

                ai_task.ai_channels.add_ai_voltage_chan(f"{self.device_name}/{self.ai_signal}")
                ai_task.timing.cfg_samp_clk_timing(
                    rate=cfg.sample_rate_hz,
                    source=f"/{self.device_name}/ao/SampleClock",
                    sample_mode=AcquisitionType.FINITE,
                    samps_per_chan=n_samples,
                )
                ai_task.triggers.start_trigger.cfg_dig_edge_start_trig(
                    f"/{self.device_name}/ao/StartTrigger"
                )

                writer = AnalogMultiChannelWriter(ao_task.out_stream, auto_start=False)
                writer.write_many_sample(ao_matrix)
                ai_task.start()
                ao_task.start()

                data = np.asarray(ai_task.read(number_of_samples_per_channel=n_samples, timeout=timeout_s))
                ao_task.wait_until_done(timeout=timeout_s)
                return data.reshape(cfg.n_y, cfg.n_x)
        finally:
            self._active_tasks = []

    def acquire_wavelength_stack(
        self,
        cfg: ScanConfig,
        wavelengths_nm: list[float],
        wavelength_controller: WavelengthController,
    ) -> np.ndarray:
        images: list[np.ndarray] = []
        for wl in wavelengths_nm:
            if self.stop_event.is_set():
                break
            wavelength_controller.set_wavelength_nm(wl)
            images.append(self.acquire_image(cfg, wavelength_nm=wl))
        if not images:
            return np.empty((0, cfg.n_y, cfg.n_x), dtype=np.float64)
        return np.stack(images, axis=0)

    def _simulate_image(self, cfg: ScanConfig, wavelength_nm: Optional[float]) -> np.ndarray:
        x = np.linspace(-1.0, 1.0, cfg.n_x)
        y = np.linspace(-1.0, 1.0, cfg.n_y)
        xx, yy = np.meshgrid(x, y)
        wl = wavelength_nm if wavelength_nm is not None else 550.0
        shift = (wl - 650.0) / 1000.0
        signal = np.exp(-((xx - shift) ** 2 + (yy + shift) ** 2) / 0.12)
        signal += 0.2 * np.exp(-((xx + 0.5 * shift) ** 2 + (yy - 0.2) ** 2) / 0.04)
        noise = 0.03 * np.random.randn(cfg.n_y, cfg.n_x)
        return signal + noise

