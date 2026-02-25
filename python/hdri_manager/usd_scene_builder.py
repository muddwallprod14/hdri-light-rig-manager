"""
USD Scene Builder — constructs a complete look dev stage using Pixar's USD Python API.

Creates a USD stage with:
  - DomeLight (HDRI environment)
  - Turntable xform (animated Y rotation)
  - LookDev camera (fixed framing)
  - Ground plane (shadow catcher)
  - Asset reference (sublayered or referenced in)

This module is DCC-agnostic — it uses only the pxr library and can run
standalone, inside Houdini, or in a headless pipeline context.
"""

from pxr import Usd, UsdGeom, UsdLux, UsdShade, Sdf, Gf, Vt, Kind


class LookDevSceneBuilder:
    """Builds a USD look dev stage from scratch."""

    DEFAULT_CONFIG = {
        "hdri_path": "",
        "hdri_rotation": 0.0,
        "hdri_exposure": 0.0,
        "hdri_tint": (1.0, 1.0, 1.0),
        "turntable_frames": 120,
        "cam_distance": 5.0,
        "cam_height": 1.2,
        "cam_focal_length": 50.0,
        "resolution": (1920, 1080),
        "ground_plane_size": 10.0,
        "ground_plane_visible": True,
    }

    def __init__(self, stage_path=None, config=None):
        self.config = dict(self.DEFAULT_CONFIG)
        if config:
            self.config.update(config)

        if stage_path:
            self.stage = Usd.Stage.CreateNew(stage_path)
        else:
            self.stage = Usd.Stage.CreateInMemory()

        UsdGeom.SetStageUpAxis(self.stage, UsdGeom.Tokens.y)
        UsdGeom.SetStageMetersPerUnit(self.stage, 0.01)

        self._root_prim = None
        self._dome_light = None
        self._camera = None
        self._turntable = None
        self._ground_plane = None
        self._asset_anchor = None

    def build(self):
        """Construct the full look dev scene."""
        self._create_root()
        self._create_dome_light()
        self._create_turntable()
        self._create_camera()
        self._create_ground_plane()
        self._create_asset_anchor()
        return self.stage

    def _create_root(self):
        self._root_prim = UsdGeom.Xform.Define(self.stage, "/LookDev")
        self.stage.SetDefaultPrim(self._root_prim.GetPrim())
        Usd.ModelAPI(self._root_prim.GetPrim()).SetKind(Kind.Tokens.assembly)

    def _create_dome_light(self):
        """Create a UsdLuxDomeLight with HDRI texture, rotation, and exposure."""
        dome_path = "/LookDev/Lighting/DomeLight"

        lighting_xform = UsdGeom.Xform.Define(self.stage, "/LookDev/Lighting")
        self._dome_light = UsdLux.DomeLight.Define(self.stage, dome_path)

        if self.config["hdri_path"]:
            self._dome_light.CreateTextureFileAttr(self.config["hdri_path"])

        self._dome_light.CreateExposureAttr(self.config["hdri_exposure"])
        self._dome_light.CreateColorAttr(Gf.Vec3f(*self.config["hdri_tint"]))

        # USD DomeLights use a texture:format attribute for lat-long vs mirrorball
        self._dome_light.CreateTextureFormatAttr(UsdLux.Tokens.latlong)

        xformable = UsdGeom.Xformable(self._dome_light.GetPrim())
        rotate_op = xformable.AddRotateYOp(opSuffix="hdriRotation")
        rotate_op.Set(self.config["hdri_rotation"])

    def _create_turntable(self):
        """
        Create a turntable Xform with keyframed Y rotation.
        The asset will be placed under this xform so it inherits the rotation.
        """
        self._turntable = UsdGeom.Xform.Define(
            self.stage, "/LookDev/Turntable"
        )

        xformable = UsdGeom.Xformable(self._turntable.GetPrim())
        rotate_op = xformable.AddRotateYOp(opSuffix="turntable")

        num_frames = self.config["turntable_frames"]
        self.stage.SetStartTimeCode(1)
        self.stage.SetEndTimeCode(num_frames)
        self.stage.SetFramesPerSecond(24)

        rotate_op.Set(0.0, Usd.TimeCode(1))
        rotate_op.Set(360.0, Usd.TimeCode(num_frames))

    def _create_camera(self):
        """Create a UsdGeomCamera positioned to frame the turntable center."""
        self._camera = UsdGeom.Camera.Define(
            self.stage, "/LookDev/LookDevCam"
        )

        cam_distance = self.config["cam_distance"]
        cam_height = self.config["cam_height"]
        focal = self.config["cam_focal_length"]

        xformable = UsdGeom.Xformable(self._camera.GetPrim())
        xformable.AddTranslateOp().Set(Gf.Vec3d(0, cam_height, cam_distance))

        # Slight downward tilt to look at origin
        import math
        tilt_deg = -math.degrees(math.atan2(cam_height, cam_distance))
        xformable.AddRotateXOp(opSuffix="tilt").Set(tilt_deg)

        self._camera.CreateFocalLengthAttr(focal)
        self._camera.CreateHorizontalApertureAttr(36.0)
        self._camera.CreateVerticalApertureAttr(24.0)
        self._camera.CreateClippingRangeAttr(Gf.Vec2f(0.1, 1000.0))

    def _create_ground_plane(self):
        """Create a ground plane mesh for shadow catching."""
        ground_path = "/LookDev/GroundPlane"
        self._ground_plane = UsdGeom.Mesh.Define(self.stage, ground_path)

        size = self.config["ground_plane_size"]
        half = size / 2.0

        self._ground_plane.CreatePointsAttr(
            Vt.Vec3fArray([
                Gf.Vec3f(-half, 0, -half),
                Gf.Vec3f(half, 0, -half),
                Gf.Vec3f(half, 0, half),
                Gf.Vec3f(-half, 0, half),
            ])
        )
        self._ground_plane.CreateFaceVertexCountsAttr(Vt.IntArray([4]))
        self._ground_plane.CreateFaceVertexIndicesAttr(
            Vt.IntArray([0, 1, 2, 3])
        )
        self._ground_plane.CreateNormalsAttr(
            Vt.Vec3fArray([Gf.Vec3f(0, 1, 0)] * 4)
        )
        self._ground_plane.SetNormalsInterpolation(UsdGeom.Tokens.vertex)

        self._ground_plane.CreateExtentAttr(
            Vt.Vec3fArray([
                Gf.Vec3f(-half, 0, -half),
                Gf.Vec3f(half, 0, half),
            ])
        )

        if not self.config["ground_plane_visible"]:
            UsdGeom.Imageable(self._ground_plane.GetPrim()).MakeInvisible()

        self._ground_plane.GetPrim().SetMetadata(
            "comment", "Shadow catcher ground plane"
        )

    def _create_asset_anchor(self):
        """
        Create an empty Xform where the artist's asset will be referenced in.
        This lives under the turntable so it inherits rotation.
        """
        self._asset_anchor = UsdGeom.Xform.Define(
            self.stage, "/LookDev/Turntable/Asset"
        )
        self._asset_anchor.GetPrim().SetMetadata(
            "comment",
            "Reference or sublayer your look dev asset onto this prim."
        )

    # --- Mutation methods (called by rig_controller / Qt panel) ---

    def set_hdri(self, hdri_path):
        """Swap the dome light HDRI texture."""
        if self._dome_light:
            self._dome_light.GetTextureFileAttr().Set(hdri_path)
            self.config["hdri_path"] = hdri_path

    def set_hdri_rotation(self, degrees):
        prim = self._dome_light.GetPrim()
        xformable = UsdGeom.Xformable(prim)
        for op in xformable.GetOrderedXformOps():
            if op.GetOpName() == "xformOp:rotateY:hdriRotation":
                op.Set(float(degrees))
                break
        self.config["hdri_rotation"] = degrees

    def set_hdri_exposure(self, value):
        if self._dome_light:
            self._dome_light.GetExposureAttr().Set(float(value))
            self.config["hdri_exposure"] = value

    def set_hdri_tint(self, rgb_tuple):
        if self._dome_light:
            self._dome_light.GetColorAttr().Set(Gf.Vec3f(*rgb_tuple))
            self.config["hdri_tint"] = rgb_tuple

    def set_camera_distance(self, distance):
        if self._camera:
            xformable = UsdGeom.Xformable(self._camera.GetPrim())
            for op in xformable.GetOrderedXformOps():
                if op.GetOpName() == "xformOp:translate":
                    current = op.Get()
                    op.Set(Gf.Vec3d(current[0], current[1], float(distance)))
                    break
            self.config["cam_distance"] = distance

    def set_camera_height(self, height):
        if self._camera:
            xformable = UsdGeom.Xformable(self._camera.GetPrim())
            for op in xformable.GetOrderedXformOps():
                if op.GetOpName() == "xformOp:translate":
                    current = op.Get()
                    op.Set(Gf.Vec3d(current[0], float(height), current[2]))
                    break
            self.config["cam_height"] = height

    def set_turntable_frames(self, num_frames):
        """Update the turntable animation duration."""
        if self._turntable:
            prim = self._turntable.GetPrim()
            xformable = UsdGeom.Xformable(prim)
            for op in xformable.GetOrderedXformOps():
                if op.GetOpName() == "xformOp:rotateY:turntable":
                    op.Set(0.0, Usd.TimeCode(1))
                    op.Set(360.0, Usd.TimeCode(num_frames))
                    break
            self.stage.SetEndTimeCode(num_frames)
            self.config["turntable_frames"] = num_frames

    def reference_asset(self, asset_usd_path, prim_path=None):
        """
        Reference an external USD asset onto the turntable anchor.
        This is how an artist loads their character/prop into the look dev scene.
        """
        anchor = self.stage.GetPrimAtPath("/LookDev/Turntable/Asset")
        if not anchor:
            return

        if prim_path:
            anchor.GetReferences().AddReference(asset_usd_path, Sdf.Path(prim_path))
        else:
            anchor.GetReferences().AddReference(asset_usd_path)

    def add_hdri_variant_set(self, hdri_map):
        """
        Create a USD VariantSet on the dome light for HDRI switching.
        hdri_map: dict of {"variant_name": "/path/to/hdri.exr", ...}

        This lets artists switch HDRIs via USD variant selection instead of
        file path edits — cleaner for pipeline and editorial workflows.
        """
        dome_prim = self._dome_light.GetPrim()
        vset = dome_prim.GetVariantSets().AddVariantSet("hdriEnvironment")

        for name, path in hdri_map.items():
            vset.AddVariant(name)
            vset.SetVariantSelection(name)
            with vset.GetVariantEditContext():
                self._dome_light.GetTextureFileAttr().Set(path)

        if hdri_map:
            first_key = next(iter(hdri_map))
            vset.SetVariantSelection(first_key)

    def get_current_config(self):
        """Return current scene config as a serializable dict."""
        return dict(self.config)

    def save(self, path=None):
        """Export the stage to a .usda or .usd file."""
        if path:
            self.stage.Export(path)
        else:
            self.stage.Save()

    def get_stage(self):
        return self.stage


def build_lookdev_scene(output_path, hdri_path="", asset_path=None, **kwargs):
    """
    Convenience function to build a look dev scene in one call.

    Usage:
        build_lookdev_scene(
            "/tmp/lookdev.usda",
            hdri_path="/hdri/studio_softbox.exr",
            asset_path="/assets/character.usd",
            cam_distance=6.0,
            turntable_frames=240,
        )
    """
    config = dict(LookDevSceneBuilder.DEFAULT_CONFIG)
    config["hdri_path"] = hdri_path
    config.update(kwargs)

    builder = LookDevSceneBuilder(stage_path=output_path, config=config)
    builder.build()

    if asset_path:
        builder.reference_asset(asset_path)

    builder.save()
    return builder
