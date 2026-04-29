from __future__ import annotations

from dataclasses import asdict, dataclass, field


@dataclass
class GalvoCalibration:
    """Angle/voltage conversion settings for both galvo axes."""

    x_deg_per_volt: float = 2.0  # 20 deg @ 10 V -> 2 deg/V
    y_deg_per_volt: float = 2.0
    x_offset_volt: float = 0.0
    y_offset_volt: float = 0.0

    def to_dict(self) -> dict:
        return asdict(self)

    @classmethod
    def from_dict(cls, payload: dict) -> "GalvoCalibration":
        return cls(
            x_deg_per_volt=float(payload.get("x_deg_per_volt", 2.0)),
            y_deg_per_volt=float(payload.get("y_deg_per_volt", 2.0)),
            x_offset_volt=float(payload.get("x_offset_volt", 0.0)),
            y_offset_volt=float(payload.get("y_offset_volt", 0.0)),
        )


@dataclass
class ScanConfig:
    n_x: int
    n_y: int
    width_deg: float
    height_deg: float
    sample_rate_hz: float

    def to_dict(self) -> dict:
        return asdict(self)

    @classmethod
    def from_dict(cls, payload: dict) -> "ScanConfig":
        return cls(
            n_x=int(payload.get("n_x", 256)),
            n_y=int(payload.get("n_y", 256)),
            width_deg=float(payload.get("width_deg", 10.0)),
            height_deg=float(payload.get("height_deg", 10.0)),
            sample_rate_hz=float(payload.get("sample_rate_hz", 50_000.0)),
        )


@dataclass
class AppConfig:
    device_name: str = "Dev1"
    ao_x: str = "ao0"
    ao_y: str = "ao1"
    ai_signal: str = "ai0"
    ao_min_volt: float = -10.0
    ao_max_volt: float = 10.0
    wavelength_backend: str = "mock"
    lltf_dll_path: str = ""
    lltf_config_file: str = ""
    lltf_system_name: str = ""
    mode: str = "Single image"
    wl_min_nm: int = 500
    wl_max_nm: int = 700
    wl_step_nm: int = 10
    last_preset: str = ""
    scan: ScanConfig = field(default_factory=lambda: ScanConfig(256, 256, 10.0, 10.0, 50_000.0))
    calibration: GalvoCalibration = field(default_factory=GalvoCalibration)

    def to_dict(self) -> dict:
        return {
            "device_name": self.device_name,
            "ao_x": self.ao_x,
            "ao_y": self.ao_y,
            "ai_signal": self.ai_signal,
            "ao_min_volt": self.ao_min_volt,
            "ao_max_volt": self.ao_max_volt,
            "wavelength_backend": self.wavelength_backend,
            "lltf_dll_path": self.lltf_dll_path,
            "lltf_config_file": self.lltf_config_file,
            "lltf_system_name": self.lltf_system_name,
            "mode": self.mode,
            "wl_min_nm": self.wl_min_nm,
            "wl_max_nm": self.wl_max_nm,
            "wl_step_nm": self.wl_step_nm,
            "last_preset": self.last_preset,
            "scan": self.scan.to_dict(),
            "calibration": self.calibration.to_dict(),
        }

    @classmethod
    def from_dict(cls, payload: dict) -> "AppConfig":
        return cls(
            device_name=str(payload.get("device_name", "Dev1")),
            ao_x=str(payload.get("ao_x", "ao0")),
            ao_y=str(payload.get("ao_y", "ao1")),
            ai_signal=str(payload.get("ai_signal", "ai0")),
            ao_min_volt=float(payload.get("ao_min_volt", -10.0)),
            ao_max_volt=float(payload.get("ao_max_volt", 10.0)),
            wavelength_backend=str(payload.get("wavelength_backend", "mock")),
            lltf_dll_path=str(payload.get("lltf_dll_path", "")),
            lltf_config_file=str(payload.get("lltf_config_file", "")),
            lltf_system_name=str(payload.get("lltf_system_name", "")),
            mode=str(payload.get("mode", "Single image")),
            wl_min_nm=int(payload.get("wl_min_nm", 500)),
            wl_max_nm=int(payload.get("wl_max_nm", 700)),
            wl_step_nm=int(payload.get("wl_step_nm", 10)),
            last_preset=str(payload.get("last_preset", "")),
            scan=ScanConfig.from_dict(payload.get("scan", {})),
            calibration=GalvoCalibration.from_dict(payload.get("calibration", {})),
        )

