"""
Rig Controller — bridge between the Qt panel and the Houdini LOP HDA.

This module abstracts all Houdini scene interaction so the panel never
calls hou directly. Supports both live HDA parameter control and
standalone USD stage editing via usd_scene_builder.
"""

import json
import os

try:
    import hou
    HOU_AVAILABLE = True
except ImportError:
    HOU_AVAILABLE = False

from .usd_scene_builder import LookDevSceneBuilder


class RigController:
    """
    Controls the LookDev Light Rig HDA and/or a standalone USD stage.

    When running inside Houdini, it drives HDA parameters directly.
    When running standalone, it manipulates the USD stage via LookDevSceneBuilder.
    """

    def __init__(self, hda_node_path=None):
        self._hda_node = None
        self._usd_builder = None

        if HOU_AVAILABLE and hda_node_path:
            self._hda_node = hou.node(hda_node_path)
            if not self._hda_node:
                raise RuntimeError(
                    f"HDA node not found at '{hda_node_path}'. "
                    f"Make sure the Look Dev Light Rig is in the scene."
                )

    @classmethod
    def from_hda(cls, node_path="/stage/lookdev_light_rig1"):
        return cls(hda_node_path=node_path)

    @classmethod
    def from_usd(cls, stage_path=None, config=None):
        ctrl = cls()
        ctrl._usd_builder = LookDevSceneBuilder(
            stage_path=stage_path, config=config
        )
        ctrl._usd_builder.build()
        return ctrl

    @classmethod
    def find_in_scene(cls):
        """Auto-detect the LookDev Light Rig HDA in the current Houdini scene."""
        if not HOU_AVAILABLE:
            raise RuntimeError("Houdini is not available.")

        for node in hou.node("/stage").allSubChildren():
            if node.type().name().startswith("mg::lookdev_light_rig"):
                return cls(hda_node_path=node.path())

        for node in hou.node("/obj").allSubChildren():
            if node.type().name().startswith("mg::lookdev_light_rig"):
                return cls(hda_node_path=node.path())

        raise RuntimeError(
            "No Look Dev Light Rig found in scene. "
            "Create one first using the shelf tool or Tab menu."
        )

    # --- HDRI Controls ---

    def set_hdri(self, filepath):
        if self._hda_node:
            self._hda_node.parm("hdri_path").set(filepath)
        if self._usd_builder:
            self._usd_builder.set_hdri(filepath)

    def get_hdri(self):
        if self._hda_node:
            return self._hda_node.parm("hdri_path").eval()
        if self._usd_builder:
            return self._usd_builder.config.get("hdri_path", "")
        return ""

    def set_hdri_rotation(self, degrees):
        if self._hda_node:
            self._hda_node.parm("hdri_rotation").set(float(degrees))
        if self._usd_builder:
            self._usd_builder.set_hdri_rotation(degrees)

    def get_hdri_rotation(self):
        if self._hda_node:
            return self._hda_node.parm("hdri_rotation").eval()
        if self._usd_builder:
            return self._usd_builder.config.get("hdri_rotation", 0.0)
        return 0.0

    def set_hdri_exposure(self, value):
        if self._hda_node:
            self._hda_node.parm("hdri_exposure").set(float(value))
        if self._usd_builder:
            self._usd_builder.set_hdri_exposure(value)

    def get_hdri_exposure(self):
        if self._hda_node:
            return self._hda_node.parm("hdri_exposure").eval()
        if self._usd_builder:
            return self._usd_builder.config.get("hdri_exposure", 0.0)
        return 0.0

    def set_hdri_tint(self, r, g, b):
        if self._hda_node:
            self._hda_node.parmTuple("hdri_tint").set((r, g, b))
        if self._usd_builder:
            self._usd_builder.set_hdri_tint((r, g, b))

    def get_hdri_tint(self):
        if self._hda_node:
            return tuple(self._hda_node.parmTuple("hdri_tint").eval())
        if self._usd_builder:
            return self._usd_builder.config.get("hdri_tint", (1.0, 1.0, 1.0))
        return (1.0, 1.0, 1.0)

    # --- Turntable Controls ---

    def set_turntable_frames(self, num_frames):
        if self._hda_node:
            self._hda_node.parm("turntable_frames").set(int(num_frames))
        if self._usd_builder:
            self._usd_builder.set_turntable_frames(num_frames)

    def get_turntable_frames(self):
        if self._hda_node:
            return self._hda_node.parm("turntable_frames").eval()
        if self._usd_builder:
            return self._usd_builder.config.get("turntable_frames", 120)
        return 120

    def set_turntable_offset(self, degrees):
        if self._hda_node:
            self._hda_node.parm("turntable_offset").set(float(degrees))

    # --- Camera Controls ---

    def set_camera_distance(self, distance):
        if self._hda_node:
            self._hda_node.parm("cam_distance").set(float(distance))
        if self._usd_builder:
            self._usd_builder.set_camera_distance(distance)

    def get_camera_distance(self):
        if self._hda_node:
            return self._hda_node.parm("cam_distance").eval()
        if self._usd_builder:
            return self._usd_builder.config.get("cam_distance", 5.0)
        return 5.0

    def set_camera_height(self, height):
        if self._hda_node:
            self._hda_node.parm("cam_height").set(float(height))
        if self._usd_builder:
            self._usd_builder.set_camera_height(height)

    def get_camera_height(self):
        if self._hda_node:
            return self._hda_node.parm("cam_height").eval()
        if self._usd_builder:
            return self._usd_builder.config.get("cam_height", 1.2)
        return 1.2

    def set_focal_length(self, focal):
        if self._hda_node:
            self._hda_node.parm("cam_focal").set(float(focal))

    # --- Scene Controls ---

    def set_ground_visible(self, visible):
        if self._hda_node:
            self._hda_node.parm("ground_visible").set(visible)

    def set_key_light_enabled(self, enabled):
        if self._hda_node:
            self._hda_node.parm("key_light_enabled").set(enabled)

    def set_key_light_angle(self, degrees):
        if self._hda_node:
            self._hda_node.parm("key_light_angle").set(float(degrees))

    def set_key_light_intensity(self, value):
        if self._hda_node:
            self._hda_node.parm("key_light_intensity").set(float(value))

    # --- Asset Loading ---

    def load_asset(self, usd_filepath, prim_path=""):
        if self._hda_node:
            self._hda_node.parm("asset_filepath").set(usd_filepath)
            if prim_path:
                self._hda_node.parm("asset_primpath").set(prim_path)
        if self._usd_builder:
            self._usd_builder.reference_asset(usd_filepath, prim_path or None)

    # --- Preset System ---

    def save_preset(self, preset_path):
        """Save current rig state to a JSON preset file."""
        state = self.get_state()
        os.makedirs(os.path.dirname(preset_path), exist_ok=True)
        with open(preset_path, "w") as f:
            json.dump(state, f, indent=2)

    def load_preset(self, preset_path):
        """Load a JSON preset and apply it to the rig."""
        with open(preset_path, "r") as f:
            state = json.load(f)
        self.apply_state(state)

    def get_state(self):
        """Capture the current rig state as a serializable dict."""
        return {
            "hdri_path": self.get_hdri(),
            "hdri_rotation": self.get_hdri_rotation(),
            "hdri_exposure": self.get_hdri_exposure(),
            "hdri_tint": list(self.get_hdri_tint()),
            "turntable_frames": self.get_turntable_frames(),
            "cam_distance": self.get_camera_distance(),
            "cam_height": self.get_camera_height(),
        }

    def apply_state(self, state):
        """Apply a state dict to the rig."""
        if "hdri_path" in state:
            self.set_hdri(state["hdri_path"])
        if "hdri_rotation" in state:
            self.set_hdri_rotation(state["hdri_rotation"])
        if "hdri_exposure" in state:
            self.set_hdri_exposure(state["hdri_exposure"])
        if "hdri_tint" in state:
            self.set_hdri_tint(*state["hdri_tint"])
        if "turntable_frames" in state:
            self.set_turntable_frames(state["turntable_frames"])
        if "cam_distance" in state:
            self.set_camera_distance(state["cam_distance"])
        if "cam_height" in state:
            self.set_camera_height(state["cam_height"])

    # --- Rendering ---

    def render_current_frame(self):
        """Trigger a single-frame Karma render via the HDA's render ROP."""
        if not self._hda_node:
            raise RuntimeError("No HDA node connected — cannot render.")

        karma = self._hda_node.node("karma_render")
        if karma:
            karma.parm("execute").pressButton()
        else:
            raise RuntimeError("Karma render ROP not found inside HDA.")

    def get_hda_node(self):
        return self._hda_node

    def get_usd_builder(self):
        return self._usd_builder
