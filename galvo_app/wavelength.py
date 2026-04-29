from __future__ import annotations

import ctypes
import os
import time
from pathlib import Path
from threading import Lock
from typing import Callable, Optional


class LLTFError(RuntimeError):
    pass


class LLTFContrastSDK:
    """
    ctypes wrapper for Photon etc. LLTF Contrast SDK functions.
    Based on the LLTF Contrast SDK user manual (v1.2.x).
    """

    PE_SUCCESS = 0

    def __init__(self, dll_path: str, config_file: str, system_name: str = ""):
        self.dll_path = str(dll_path)
        self.config_file = str(config_file)
        self.system_name = system_name.strip()
        self._dll = None
        self._handle = ctypes.c_void_p()
        self._open = False
        self._lock = Lock()

    def initialize(self) -> None:
        if self._open:
            return

        if not Path(self.dll_path).exists():
            raise LLTFError(f"LLTF SDK DLL not found: {self.dll_path}")
        if not Path(self.config_file).exists():
            raise LLTFError(f"LLTF config file not found: {self.config_file}")

        self._dll = ctypes.CDLL(self.dll_path)
        self._configure_signatures()

        conf = ctypes.c_char_p(self.config_file.encode("utf-8"))
        status = self._dll.PE_Create(conf, ctypes.byref(self._handle))
        self._check_status(status, "PE_Create")

        if not self.system_name:
            self.system_name = self._get_first_system_name()
            if not self.system_name:
                raise LLTFError("No LLTF systems found in configuration file.")

        status = self._dll.PE_Open(self._handle, ctypes.c_char_p(self.system_name.encode("utf-8")))
        self._check_status(status, "PE_Open")
        self._open = True

    def _configure_signatures(self) -> None:
        assert self._dll is not None

        self._dll.PE_Create.argtypes = [ctypes.c_char_p, ctypes.POINTER(ctypes.c_void_p)]
        self._dll.PE_Create.restype = ctypes.c_int

        self._dll.PE_Destroy.argtypes = [ctypes.c_void_p]
        self._dll.PE_Destroy.restype = ctypes.c_int

        self._dll.PE_Open.argtypes = [ctypes.c_void_p, ctypes.c_char_p]
        self._dll.PE_Open.restype = ctypes.c_int

        self._dll.PE_Close.argtypes = [ctypes.c_void_p]
        self._dll.PE_Close.restype = ctypes.c_int

        self._dll.PE_GetSystemCount.argtypes = [ctypes.c_void_p]
        self._dll.PE_GetSystemCount.restype = ctypes.c_int

        self._dll.PE_GetSystemName.argtypes = [
            ctypes.c_void_p,
            ctypes.c_int,
            ctypes.POINTER(ctypes.c_char),
            ctypes.c_int,
        ]
        self._dll.PE_GetSystemName.restype = ctypes.c_int

        self._dll.PE_SetWavelength.argtypes = [ctypes.c_void_p, ctypes.c_double]
        self._dll.PE_SetWavelength.restype = ctypes.c_int

        self._dll.PE_GetWavelength.argtypes = [ctypes.c_void_p, ctypes.POINTER(ctypes.c_double)]
        self._dll.PE_GetWavelength.restype = ctypes.c_int

        self._dll.PE_GetWavelengthRange.argtypes = [
            ctypes.c_void_p,
            ctypes.POINTER(ctypes.c_double),
            ctypes.POINTER(ctypes.c_double),
        ]
        self._dll.PE_GetWavelengthRange.restype = ctypes.c_int

        self._dll.PE_GetStatusStr.argtypes = [ctypes.c_int]
        self._dll.PE_GetStatusStr.restype = ctypes.c_char_p

    def _check_status(self, status: int, function_name: str) -> None:
        if status == self.PE_SUCCESS:
            return
        message = f"{function_name} failed with status {status}"
        if self._dll is not None:
            try:
                err = self._dll.PE_GetStatusStr(status)
                if err:
                    message = f"{function_name} failed: {err.decode('utf-8', errors='ignore')}"
            except Exception:
                pass
        raise LLTFError(message)

    def _get_first_system_name(self) -> str:
        assert self._dll is not None
        count = int(self._dll.PE_GetSystemCount(self._handle))
        if count <= 0:
            return ""
        buf = ctypes.create_string_buffer(256)
        status = self._dll.PE_GetSystemName(self._handle, 0, buf, ctypes.sizeof(buf))
        self._check_status(status, "PE_GetSystemName")
        return buf.value.decode("utf-8", errors="ignore")

    def get_wavelength_range(self) -> tuple[float, float]:
        with self._lock:
            self.initialize()
            assert self._dll is not None
            w_min = ctypes.c_double()
            w_max = ctypes.c_double()
            status = self._dll.PE_GetWavelengthRange(self._handle, ctypes.byref(w_min), ctypes.byref(w_max))
            self._check_status(status, "PE_GetWavelengthRange")
            return float(w_min.value), float(w_max.value)

    def get_wavelength_nm(self) -> float:
        with self._lock:
            self.initialize()
            assert self._dll is not None
            wl = ctypes.c_double()
            status = self._dll.PE_GetWavelength(self._handle, ctypes.byref(wl))
            self._check_status(status, "PE_GetWavelength")
            return float(wl.value)

    def set_wavelength_nm(self, wavelength_nm: float) -> None:
        with self._lock:
            self.initialize()
            assert self._dll is not None
            status = self._dll.PE_SetWavelength(self._handle, ctypes.c_double(float(wavelength_nm)))
            self._check_status(status, "PE_SetWavelength")

    def close(self) -> None:
        with self._lock:
            if self._dll is None:
                return
            if self._open:
                try:
                    self._check_status(self._dll.PE_Close(self._handle), "PE_Close")
                finally:
                    self._open = False
            try:
                self._check_status(self._dll.PE_Destroy(self._handle), "PE_Destroy")
            finally:
                self._dll = None
                self._handle = ctypes.c_void_p()


class WavelengthController:
    """
    Wavelength API abstraction.
    - backend='mock': simulated delay only.
    - backend='lltf_sdk': Photon etc. LLTF Contrast SDK using PE_* functions.
    """

    def __init__(
        self,
        setter: Optional[Callable[[float], None]] = None,
        backend: str = "mock",
        lltf_dll_path: str = "",
        lltf_config_file: str = "",
        lltf_system_name: str = "",
    ):
        self._setter = setter
        self.backend = backend
        self._sdk: Optional[LLTFContrastSDK] = None
        if self.backend == "lltf_sdk":
            dll = lltf_dll_path or os.environ.get("LLTF_DLL_PATH", "")
            conf = lltf_config_file or os.environ.get("LLTF_CONFIG_FILE", "")
            system = lltf_system_name or os.environ.get("LLTF_SYSTEM_NAME", "")
            if not dll or not conf:
                raise LLTFError(
                    "LLTF backend selected but DLL/config path is missing. "
                    "Set them in the UI config or use LLTF_DLL_PATH and LLTF_CONFIG_FILE."
                )
            self._sdk = LLTFContrastSDK(dll_path=dll, config_file=conf, system_name=system)

    def set_wavelength_nm(self, wavelength_nm: float) -> None:
        if self._sdk is not None:
            self._sdk.set_wavelength_nm(wavelength_nm)
            return
        if self._setter is not None:
            self._setter(wavelength_nm)
        else:
            time.sleep(0.05)

    def close(self) -> None:
        if self._sdk is not None:
            self._sdk.close()

