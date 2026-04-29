# EyeMulticolor Galvo Imaging App

PyQt6 desktop application to control galvo mirrors through NI-DAQmx (`ao0`, `ao1`) and record synchronized PMT signal on `ai0`.

## Features

- Galvo raster scan generation (X/Y analog outputs).
- Synchronized AI acquisition from AO sample clock.
- Single-image acquisition and wavelength sweep acquisition.
- Wavelength range controls (`400` to `900` nm) with sweep slider viewer.
- Optional Photon etc. LLTF Contrast SDK backend for wavelength control (`PE_*` API).
- Calibration controls (`deg/V` and voltage offsets per axis).
- Preset save/load with naming convention and combo box selection.
- Preset delete action and automatic reload of the last used preset at startup.
- Hardware settings panel for channel mapping and AO voltage limits.
- TIFF export button for single image and multispectral stack.
- Modular code organization for easier hardware/API integration.

## Project Structure

- `test.py`: launcher script.
- `galvo_app/main.py`: app entrypoint.
- `galvo_app/ui.py`: PyQt6 interface and threading orchestration.
- `galvo_app/controller.py`: NI-DAQmx galvo + acquisition logic.
- `galvo_app/worker.py`: `QThread` worker object for acquisition.
- `galvo_app/wavelength.py`: placeholder wavelength controller API.
- `galvo_app/models.py`: dataclasses for scan/calibration/config.
- `galvo_app/presets.py`: config and preset storage layer.
- `app_data/config.json`: default startup configuration.
- `app_data/presets/`: stored preset files.

## Conda Setup

```bash
conda env create -f environment.yml
conda activate eyemulticolor
```

## Run

```bash
python test.py
```

## Preset Convention

- Presets are saved as: `preset_<name>.json`
- Stored in: `app_data/presets/`
- Name sanitization:
  - converted to lowercase
  - spaces/special chars replaced with `_`
  - allowed chars: letters, numbers, `_`, `-`

Example:
- Input name: `Fast Preview 256x256`
- Saved file: `preset_fast_preview_256x256.json`

Preset operations in UI:

- Save: writes/overwrites the preset and marks it as last used.
- Load: loads selected preset and marks it as last used.
- Delete: removes selected preset file from disk.
- Startup behavior: app loads `app_data/config.json`, then auto-loads `last_preset` if it exists.

## NI-DAQmx Synchronization

During each acquisition:

- AO writes full raster waveform to `ao0` and `ao1`.
- AI task (`ai0`) uses `/{device}/ao/SampleClock` as its sample clock source.
- AI start trigger uses `/{device}/ao/StartTrigger`.
- Result is reshaped to `n_y x n_x` image.

## Wavelength API Integration

You have two wavelength backends in the UI:

- `mock`: simulated delay, no hardware.
- `lltf_sdk`: Photon etc. LLTF Contrast SDK (from your manual).

For `lltf_sdk`, configure in the UI:

- `LLTF SDK DLL`: path to the SDK DLL exporting `PE_*` functions.
- `LLTF config XML`: path to `M00001####.xml`.
- `LLTF system name`: optional, leave empty to auto-select first system in XML.

Implemented LLTF SDK calls:

- `PE_Create` / `PE_Destroy`
- `PE_Open` / `PE_Close`
- `PE_GetSystemCount` / `PE_GetSystemName`
- `PE_SetWavelength`
- `PE_GetWavelength`
- `PE_GetWavelengthRange`
- `PE_GetStatusStr`

Notes:

- The manual states SDK calls are not thread-safe. The wrapper serializes calls with a lock.
- Errors are reported using SDK status strings when available.
- You can also provide paths via env vars: `LLTF_DLL_PATH`, `LLTF_CONFIG_FILE`, `LLTF_SYSTEM_NAME`.

The previous placeholder remains available:

- File: `galvo_app/wavelength.py`
- Main method used by acquisition: `WavelengthController.set_wavelength_nm()`

