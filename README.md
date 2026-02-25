# HDRI Light Rig Manager

A USD-native look development lighting tool for Houdini Solaris.

Built with Pixar's USD Python API, PySide2, and Houdini LOPs/Karma — designed for lighting and look dev workflows in feature animation and VFX production.

## What It Does

- **HDRI Browser** — Scan a folder of `.exr`/`.hdr` files, auto-generate thumbnails, click to swap lighting environments instantly
- **Turntable Rig** — Animated turntable with USD-native camera and dome light, driven by a Solaris LOP HDA
- **Live Controls** — Rotation, exposure, tint, camera distance/height — all wired to the HDA and updating in the viewport
- **Preset System** — Save and load lighting presets as JSON files for consistent look dev across shots
- **Contact Sheet** — One-click render of the asset under every HDRI, composited into a comparison grid
- **USD VariantSets** — HDRI switching via USD variants for pipeline-native scene management

## Architecture

```
hdri_light_rig_manager/
├── hda/                          # Generated Houdini Digital Asset
├── python/
│   ├── hdri_manager/
│   │   ├── usd_scene_builder.py  # Pure USD Python API (pxr) scene construction
│   │   ├── rig_controller.py     # Bridge between Qt UI and HDA/USD
│   │   ├── library.py            # HDRI folder scanner and metadata
│   │   ├── panel.py              # PySide2 panel (docks in Houdini)
│   │   ├── contact_sheet.py      # Batch render + grid compositor
│   │   └── thumbnail_generator.py# HDRI preview thumbnails (oiio/Pillow)
│   └── hdri_manager_panel.pypanel# Houdini Python Panel registration
├── scripts/
│   └── create_hda.py             # Run in Houdini to generate the LOP HDA
├── presets/                      # JSON lighting presets
├── hdri_library/                 # Drop .exr/.hdr files here
└── README.md
```

## Setup

### 1. Install the HDA

Open Houdini and run the setup script in the Python Shell:

```python
exec(open("/path/to/hdri_light_rig_manager/scripts/create_hda.py").read())
```

This creates `lookdev_light_rig.hda` in the `hda/` folder and drops the node into your scene.

### 2. Register the Python Panel

In Houdini:
1. Go to **Windows > Python Panel Editor**
2. Click **Import** and select `python/hdri_manager_panel.pypanel`
3. The "HDRI Light Rig Manager" panel will appear in your panel menu

### 3. Add HDRIs

Drop `.exr` or `.hdr` environment maps into the `hdri_library/` folder. The panel will scan and generate thumbnails automatically.

### 4. Load an Asset

On the HDA's Turntable tab, set the **Asset USD File** to your character/prop `.usd` file. It will be referenced under the turntable so it inherits the rotation.

## Usage

### USD Scene Builder (Standalone)

The `usd_scene_builder.py` module works without Houdini — pure `pxr` USD Python API:

```python
from hdri_manager.usd_scene_builder import build_lookdev_scene

build_lookdev_scene(
    "/tmp/lookdev.usda",
    hdri_path="/hdri/studio_softbox.exr",
    asset_path="/assets/character.usd",
    cam_distance=6.0,
    turntable_frames=240,
)
```

### HDRI Variant Sets

Create USD VariantSets for pipeline-native HDRI switching:

```python
from hdri_manager.usd_scene_builder import LookDevSceneBuilder

builder = LookDevSceneBuilder(stage_path="/tmp/lookdev.usda")
builder.build()
builder.add_hdri_variant_set({
    "Studio": "/hdri/studio.exr",
    "Outdoor": "/hdri/outdoor.exr",
    "Sunset": "/hdri/sunset.exr",
})
builder.save()
```

### Presets

Save and load lighting setups:

```python
from hdri_manager.rig_controller import RigController

rig = RigController.find_in_scene()
rig.save_preset("/path/to/presets/my_setup.json")
rig.load_preset("/path/to/presets/dramatic_rim.json")
```

## Tech Stack

| Layer | Technology |
|-------|-----------|
| Scene construction | Pixar USD Python API (`pxr`) |
| DCC integration | Houdini Solaris LOPs, Karma XPU |
| HDA | Houdini Digital Asset (LOP level) |
| UI framework | PySide2 / Qt |
| Image processing | OpenImageIO (oiio) / Pillow |
| Data persistence | JSON presets |

## Requirements

- Houdini 19.5+ (for Solaris/LOP support and Karma)
- Python 3.9+
- PySide2 (bundled with Houdini)
- Pixar USD (`pxr` — bundled with Houdini)
- Pillow (for contact sheet compositing): `pip install Pillow`
- OpenImageIO (optional, for high-quality HDRI thumbnails)

## Author

**Mark Gross** — Technical Artist  
[cmptr.co](https://cmptr.co) · [GitHub](https://github.com/muddwallprod14)
