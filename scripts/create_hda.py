"""
Create LookDev Light Rig HDA — Solaris/LOP version.

Run this script inside Houdini's Python Shell or Script Editor.
It creates a LOP-level HDA with USD-native dome lighting, turntable,
camera, and ground plane — all wired up with a tabbed parameter interface.

Usage (in Houdini Python Shell):
    exec(open("/path/to/hdri_light_rig_manager/scripts/create_hda.py").read())
"""

import hou
import os


HDA_NAME = "lookdev_light_rig"
HDA_LABEL = "Look Dev Light Rig"
HDA_CATEGORY = "Lop"
HDA_VERSION = "1.0"
HDA_DIR = os.path.join(
    os.path.expanduser("~"),
    "projects", "hdri_light_rig_manager", "hda"
)
HDA_FILE = os.path.join(HDA_DIR, f"{HDA_NAME}.hda")

os.makedirs(HDA_DIR, exist_ok=True)


def create_hda():
    stage_net = hou.node("/stage")
    if not stage_net:
        stage_net = hou.node("/obj").createNode("lopnet", "stage")

    subnet = stage_net.createNode("subnet", HDA_NAME)

    hda_node = subnet.createDigitalAsset(
        name=f"mg::{HDA_NAME}::{HDA_VERSION}",
        hda_file_name=HDA_FILE,
        description=HDA_LABEL,
        min_num_inputs=0,
        max_num_inputs=1,
    )

    hda_def = hda_node.type().definition()
    hda_def.addSection("ExtraFileOptions", "")

    _build_network(hda_node)
    _build_parm_interface(hda_node)
    _connect_expressions(hda_node)

    hda_node.layoutChildren()
    hda_def.save(HDA_FILE, hda_node)

    print(f"[LookDev Light Rig] HDA saved to: {HDA_FILE}")
    print(f"[LookDev Light Rig] Node created at: {hda_node.path()}")

    return hda_node


def _build_network(hda_node):
    """Create all LOP nodes inside the HDA subnet."""

    # --- Scene root ---
    scene_import = hda_node.createNode("scenegraphlayout", "scene_root")
    # This just ensures a clean stage entry point

    # --- Turntable Xform ---
    turntable_xform = hda_node.createNode("xform", "turntable_xform")
    turntable_xform.setColor(hou.Color((0.3, 0.7, 0.3)))
    turntable_xform.parm("primpath").set("/LookDev/Turntable")
    turntable_xform.parm("createaliasaliases").set(0)

    # --- Asset Reference ---
    # SOP Import or Reference LOP for bringing in the artist's asset
    ref_node = hda_node.createNode("reference", "asset_reference")
    ref_node.setColor(hou.Color((0.9, 0.6, 0.2)))
    ref_node.parm("primpath").set("/LookDev/Turntable/Asset")

    # --- Dome Light ---
    dome = hda_node.createNode("domelight", "dome_light")
    dome.setColor(hou.Color((1.0, 0.9, 0.4)))
    dome.parm("primpath").set("/LookDev/Lighting/DomeLight")
    dome.parm("xn__inputsintensity_i0b").set(1.0)

    # --- Camera ---
    cam = hda_node.createNode("camera", "lookdev_cam")
    cam.setColor(hou.Color((0.4, 0.6, 0.9)))
    cam.parm("primpath").set("/LookDev/LookDevCam")

    # --- Ground Plane ---
    ground = hda_node.createNode("grid", "ground_plane")
    ground.setColor(hou.Color((0.5, 0.5, 0.5)))

    ground_xform = hda_node.createNode("xform", "ground_xform")
    ground_xform.parm("primpath").set("/LookDev/GroundPlane")

    # --- Material for ground (matte shadow catcher) ---
    mat_lib = hda_node.createNode("materiallibrary", "shadow_catcher_mat")
    mat_lib.setColor(hou.Color((0.7, 0.3, 0.7)))

    mat_assign = hda_node.createNode("assignmaterial", "assign_ground_mat")

    # --- Render Settings (Karma) ---
    karma_settings = hda_node.createNode("karmarenderproperties", "render_settings")
    karma_settings.setColor(hou.Color((0.8, 0.3, 0.3)))

    # --- Render ROP (Karma) ---
    karma_rop = hda_node.createNode("usdrender_rop", "karma_render")
    karma_rop.setColor(hou.Color((0.8, 0.2, 0.2)))
    karma_rop.setRenderFlag(True)

    # --- Merge ---
    merge = hda_node.createNode("merge", "merge_all")

    # --- Wiring ---
    # Turntable gets the stage input (or upstream)
    turntable_xform.setInput(0, scene_import)

    # Asset reference goes under turntable
    ref_node.setInput(0, turntable_xform)

    # Ground plane chain
    ground_xform.setInput(0, ground)

    # Merge asset reference, dome, camera, ground
    merge.setInput(0, ref_node)
    merge.setInput(1, dome)
    merge.setInput(2, cam)
    merge.setInput(3, ground_xform)
    merge.setInput(4, mat_lib)

    # Material assignment after merge
    mat_assign.setInput(0, merge)

    # Render settings
    karma_settings.setInput(0, mat_assign)

    # Render ROP at the end
    karma_rop.setInput(0, karma_settings)

    # Set the subnet output
    output = hda_node.node("output0")
    if output:
        output.setInput(0, karma_settings)
    else:
        null_out = hda_node.createNode("null", "OUT")
        null_out.setInput(0, karma_settings)
        null_out.setDisplayFlag(True)


def _build_parm_interface(hda_node):
    """Create the tabbed parameter interface on the HDA."""

    ptg = hda_node.parmTemplateGroup()

    # Remove default subnet parms
    for parm in list(ptg.entries()):
        ptg.remove(parm)

    # ===== HDRI TAB =====
    hdri_folder = hou.FolderParmTemplate(
        "hdri_folder", "HDRI", folder_type=hou.folderType.Tabs
    )

    hdri_folder.addParmTemplate(hou.StringParmTemplate(
        "hdri_path", "HDRI File", 1,
        default_value=("",),
        string_type=hou.stringParmType.FileReference,
        file_type=hou.fileType.Image,
        help="Path to an .exr or .hdr environment map."
    ))
    hdri_folder.addParmTemplate(hou.FloatParmTemplate(
        "hdri_rotation", "Rotation", 1,
        default_value=(0.0,),
        min=0.0, max=360.0,
        help="Rotate the dome light environment around Y."
    ))
    hdri_folder.addParmTemplate(hou.FloatParmTemplate(
        "hdri_exposure", "Exposure", 1,
        default_value=(0.0,),
        min=-5.0, max=5.0,
        help="Exposure bias on the dome light."
    ))
    hdri_folder.addParmTemplate(hou.FloatParmTemplate(
        "hdri_tint", "Tint", 3,
        default_value=(1.0, 1.0, 1.0),
        min=0.0, max=1.0,
        look=hou.parmLook.ColorSquare,
        naming_scheme=hou.parmNamingScheme.RGBA,
        help="Color tint applied to the dome light."
    ))
    hdri_folder.addParmTemplate(hou.SeparatorParmTemplate("sep_hdri"))
    hdri_folder.addParmTemplate(hou.MenuParmTemplate(
        "hdri_format", "Texture Format", ("latlong", "mirrorBall", "angular"),
        menu_labels=("Lat-Long", "Mirror Ball", "Angular"),
        default_value=0,
        help="How the HDRI texture is mapped onto the dome."
    ))

    ptg.append(hdri_folder)

    # ===== TURNTABLE TAB =====
    turntable_folder = hou.FolderParmTemplate(
        "turntable_folder", "Turntable", folder_type=hou.folderType.Tabs
    )

    turntable_folder.addParmTemplate(hou.StringParmTemplate(
        "asset_filepath", "Asset USD File", 1,
        default_value=("",),
        string_type=hou.stringParmType.FileReference,
        file_type=hou.fileType.Geometry,
        help="Path to the USD asset file to load for look dev."
    ))
    turntable_folder.addParmTemplate(hou.StringParmTemplate(
        "asset_primpath", "Asset Prim Path", 1,
        default_value=("",),
        help="Optional: specific prim path within the USD file."
    ))
    turntable_folder.addParmTemplate(hou.SeparatorParmTemplate("sep_tt"))
    turntable_folder.addParmTemplate(hou.IntParmTemplate(
        "turntable_frames", "Turntable Frames", 1,
        default_value=(120,),
        min=24, max=480,
        help="Number of frames for a full 360° rotation."
    ))
    turntable_folder.addParmTemplate(hou.FloatParmTemplate(
        "turntable_offset", "Start Angle", 1,
        default_value=(0.0,),
        min=0.0, max=360.0,
        help="Initial rotation offset before animation begins."
    ))

    ptg.append(turntable_folder)

    # ===== CAMERA TAB =====
    cam_folder = hou.FolderParmTemplate(
        "camera_folder", "Camera", folder_type=hou.folderType.Tabs
    )

    cam_folder.addParmTemplate(hou.FloatParmTemplate(
        "cam_distance", "Distance", 1,
        default_value=(5.0,),
        min=1.0, max=20.0,
        help="Camera distance from turntable center."
    ))
    cam_folder.addParmTemplate(hou.FloatParmTemplate(
        "cam_height", "Height", 1,
        default_value=(1.2,),
        min=0.0, max=5.0,
        help="Camera height above ground."
    ))
    cam_folder.addParmTemplate(hou.FloatParmTemplate(
        "cam_focal", "Focal Length", 1,
        default_value=(50.0,),
        min=12.0, max=200.0,
        help="Camera focal length in mm."
    ))
    cam_folder.addParmTemplate(hou.IntParmTemplate(
        "cam_res", "Resolution", 2,
        default_value=(1920, 1080),
        min=256, max=4096,
        naming_scheme=hou.parmNamingScheme.Base1,
        help="Render resolution (width x height)."
    ))

    ptg.append(cam_folder)

    # ===== SCENE TAB =====
    scene_folder = hou.FolderParmTemplate(
        "scene_folder", "Scene", folder_type=hou.folderType.Tabs
    )

    scene_folder.addParmTemplate(hou.ToggleParmTemplate(
        "ground_visible", "Ground Plane",
        default_value=True,
        help="Show/hide the ground plane shadow catcher."
    ))
    scene_folder.addParmTemplate(hou.FloatParmTemplate(
        "ground_size", "Ground Size", 1,
        default_value=(10.0,),
        min=1.0, max=50.0,
        help="Size of the ground plane."
    ))
    scene_folder.addParmTemplate(hou.SeparatorParmTemplate("sep_scene"))
    scene_folder.addParmTemplate(hou.ToggleParmTemplate(
        "key_light_enabled", "Enable Key Light",
        default_value=False,
        help="Add a secondary directional key/rim light."
    ))
    scene_folder.addParmTemplate(hou.FloatParmTemplate(
        "key_light_angle", "Key Light Angle", 1,
        default_value=(45.0,),
        min=0.0, max=360.0,
        help="Y rotation of the key light.",
        disable_when="{ key_light_enabled == 0 }",
    ))
    scene_folder.addParmTemplate(hou.FloatParmTemplate(
        "key_light_intensity", "Key Light Intensity", 1,
        default_value=(0.5,),
        min=0.0, max=5.0,
        help="Brightness of the key light.",
        disable_when="{ key_light_enabled == 0 }",
    ))

    ptg.append(scene_folder)

    # ===== RENDER TAB =====
    render_folder = hou.FolderParmTemplate(
        "render_folder", "Render", folder_type=hou.folderType.Tabs
    )

    render_folder.addParmTemplate(hou.StringParmTemplate(
        "render_output", "Output Path", 1,
        default_value=("$HIP/render/lookdev.$F4.exr",),
        string_type=hou.stringParmType.FileReference,
        file_type=hou.fileType.Image,
        help="Render output file path."
    ))
    render_folder.addParmTemplate(hou.MenuParmTemplate(
        "render_engine", "Render Engine",
        ("karma_cpu", "karma_xpu"),
        menu_labels=("Karma CPU", "Karma XPU"),
        default_value=0,
        help="Select Karma rendering backend."
    ))
    render_folder.addParmTemplate(hou.IntParmTemplate(
        "render_samples", "Max Samples", 1,
        default_value=(128,),
        min=16, max=4096,
        help="Maximum path tracing samples."
    ))
    render_folder.addParmTemplate(hou.SeparatorParmTemplate("sep_render"))
    render_folder.addParmTemplate(hou.ButtonParmTemplate(
        "btn_render_frame", "Render Current Frame",
        help="Render the current frame with Karma.",
    ))
    render_folder.addParmTemplate(hou.ButtonParmTemplate(
        "btn_render_turntable", "Render Turntable",
        help="Render the full turntable animation.",
    ))
    render_folder.addParmTemplate(hou.ButtonParmTemplate(
        "btn_contact_sheet", "Render Contact Sheet",
        help="Render asset under all HDRIs and generate comparison grid.",
    ))

    ptg.append(render_folder)

    hda_node.setParmTemplateGroup(ptg)


def _connect_expressions(hda_node):
    """Wire HDA parameters to the internal LOP node properties via expressions."""

    # --- Dome Light ---
    dome = hda_node.node("dome_light")
    if dome:
        _try_set_expr(dome, "xn__inputstexturefile_r0b",
                       'chs("../hdri_path")', is_string=True)
        _try_set_expr(dome, "xn__inputsintensity_i0b",
                       'ch("../hdri_exposure")')
        _try_set_expr(dome, "ry", 'ch("../hdri_rotation")')

    # --- Camera ---
    cam = hda_node.node("lookdev_cam")
    if cam:
        _try_set_expr(cam, "tz", 'ch("../cam_distance")')
        _try_set_expr(cam, "ty", 'ch("../cam_height")')
        _try_set_expr(cam, "focal", 'ch("../cam_focal")')

    # --- Turntable ---
    turntable = hda_node.node("turntable_xform")
    if turntable:
        expr = (
            'ch("../turntable_offset") + '
            '(($F - 1) / ch("../turntable_frames")) * 360'
        )
        _try_set_expr(turntable, "ry", expr)

    # --- Asset Reference ---
    ref_node = hda_node.node("asset_reference")
    if ref_node:
        _try_set_expr(ref_node, "filepath1",
                       'chs("../asset_filepath")', is_string=True)

    # --- Ground Plane ---
    ground = hda_node.node("ground_plane")
    if ground:
        _try_set_expr(ground, "sizex", 'ch("../ground_size")')
        _try_set_expr(ground, "sizey", 'ch("../ground_size")')

    # --- Karma Render ---
    karma = hda_node.node("karma_render")
    if karma:
        _try_set_expr(karma, "picture",
                       'chs("../render_output")', is_string=True)


def _try_set_expr(node, parm_name, expression, is_string=False):
    """Safely set an expression on a parameter, handling missing parms."""
    parm = node.parm(parm_name)
    if not parm:
        alt_names = [p.name() for p in node.parms()
                     if parm_name.split("_")[-1] in p.name()]
        if alt_names:
            parm = node.parm(alt_names[0])
    if parm:
        try:
            if is_string:
                parm.set(expression, language=hou.exprLanguage.Hscript)
            else:
                parm.setExpression(expression, language=hou.exprLanguage.Hscript)
        except Exception as e:
            print(f"  [warn] Could not set expression on {node.name()}.{parm_name}: {e}")
    else:
        print(f"  [info] Parm '{parm_name}' not found on {node.name()} — "
              f"manual wiring may be needed.")


# --- Run ---
if __name__ == "__main__" or hou.isUIAvailable():
    node = create_hda()
    hou.ui.displayMessage(
        f"Look Dev Light Rig HDA created!\n\nSaved to:\n{HDA_FILE}",
        title="HDA Created"
    )
