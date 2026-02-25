"""
Contact Sheet Generator — batch renders an asset under every HDRI in the
library and composites the results into a single comparison grid image.

This is the portfolio showcase feature: one click produces a visual
comparison of how an asset looks under all available lighting conditions.

Supports two render backends:
  1. Houdini Karma (via HDA's render ROP) — full quality PBR
  2. USD Hydra Storm (via pxr.UsdImagingGL) — fast OpenGL preview
"""

import os
import math
import time
from typing import List, Optional, Tuple

try:
    import hou
    HOU_AVAILABLE = True
except ImportError:
    HOU_AVAILABLE = False


class ContactSheetGenerator:
    """
    Generates a contact sheet by rendering an asset under multiple HDRIs.
    """

    def __init__(
        self,
        rig_controller,
        library,
        output_dir=None,
        cell_size=(480, 270),
        columns=4,
        label_height=28,
    ):
        self.rig = rig_controller
        self.library = library
        self.cell_width, self.cell_height = cell_size
        self.columns = columns
        self.label_height = label_height
        self.output_dir = output_dir or os.path.join(
            os.path.expanduser("~"),
            "projects", "hdri_light_rig_manager", "output"
        )
        os.makedirs(self.output_dir, exist_ok=True)

    def generate(
        self,
        turntable_frame=None,
        output_filename=None,
        render_method="opengl",
        progress_callback=None,
    ) -> str:
        """
        Render the asset under all HDRIs and composite a contact sheet.

        Args:
            turntable_frame: Which turntable frame to render (3/4 view by default)
            output_filename: Name of the output image file
            render_method: "karma", "opengl", or "screenshot"
            progress_callback: callable(current, total, hdri_name) for UI updates

        Returns:
            Path to the generated contact sheet image.
        """
        entries = self.library.get_entries()
        if not entries:
            raise ValueError("No HDRIs found in library.")

        if turntable_frame is None:
            total_frames = self.rig.get_turntable_frames()
            turntable_frame = int(total_frames * 0.375)

        if HOU_AVAILABLE:
            hou.setFrame(turntable_frame)

        renders = []
        original_hdri = self.rig.get_hdri()

        try:
            for i, entry in enumerate(entries):
                if progress_callback:
                    progress_callback(i, len(entries), entry.name)

                self.rig.set_hdri(entry.filepath)

                if HOU_AVAILABLE:
                    hou.ui.triggerUpdate()

                render_path = os.path.join(
                    self.output_dir, f"_contact_{i:03d}_{entry.name}.jpg"
                )

                success = self._render_frame(
                    render_path, render_method, turntable_frame
                )

                renders.append({
                    "path": render_path if success else None,
                    "name": entry.name,
                    "hdri_file": entry.filename,
                })

        finally:
            self.rig.set_hdri(original_hdri)

        if not output_filename:
            timestamp = time.strftime("%Y%m%d_%H%M%S")
            output_filename = f"contact_sheet_{timestamp}.jpg"

        output_path = os.path.join(self.output_dir, output_filename)
        self._composite_grid(renders, output_path)

        self._cleanup_temp_renders(renders)

        return output_path

    def _render_frame(self, output_path, method, frame) -> bool:
        """Render a single frame using the specified method."""
        if method == "karma" and HOU_AVAILABLE:
            return self._render_karma(output_path, frame)
        elif method == "opengl" and HOU_AVAILABLE:
            return self._render_opengl(output_path, frame)
        elif method == "screenshot" and HOU_AVAILABLE:
            return self._render_screenshot(output_path)
        return False

    def _render_karma(self, output_path, frame) -> bool:
        """Render using the HDA's Karma ROP."""
        try:
            hda = self.rig.get_hda_node()
            if not hda:
                return False

            karma = hda.node("karma_render")
            if not karma:
                return False

            orig_output = karma.parm("picture").unexpandedString()
            karma.parm("picture").set(output_path)

            karma.parm("f1").set(frame)
            karma.parm("f2").set(frame)
            karma.parm("execute").pressButton()

            karma.parm("picture").set(orig_output)
            return os.path.exists(output_path)

        except Exception as e:
            print(f"[contact_sheet] Karma render error: {e}")
            return False

    def _render_opengl(self, output_path, frame) -> bool:
        """Render using Houdini's OpenGL flipbook."""
        try:
            viewer = _get_scene_viewer()
            if not viewer:
                return False

            settings = viewer.flipbookSettings()
            settings.frameRange((frame, frame))
            settings.outputToMPlay(False)
            settings.output(output_path)
            settings.useResolution(True)
            settings.resolution((self.cell_width * 2, self.cell_height * 2))

            viewer.flipbook(settings=settings)
            return os.path.exists(output_path)

        except Exception as e:
            print(f"[contact_sheet] OpenGL render error: {e}")
            return False

    def _render_screenshot(self, output_path) -> bool:
        """Take a viewport screenshot."""
        try:
            viewer = _get_scene_viewer()
            if not viewer:
                return False

            viewer.curViewport().saveAsImage(
                output_path,
                self.cell_width * 2,
                self.cell_height * 2,
            )
            return os.path.exists(output_path)

        except Exception as e:
            print(f"[contact_sheet] Screenshot error: {e}")
            return False

    def _composite_grid(self, renders, output_path):
        """Composite all renders into a labeled grid image."""
        try:
            from PIL import Image, ImageDraw, ImageFont
        except ImportError:
            print("[contact_sheet] Pillow is required for contact sheet compositing.")
            print("[contact_sheet] Install with: pip install Pillow")
            return

        total = len(renders)
        rows = math.ceil(total / self.columns)

        grid_w = self.columns * self.cell_width
        grid_h = rows * (self.cell_height + self.label_height)

        grid = Image.new("RGB", (grid_w, grid_h), color=(18, 18, 24))
        draw = ImageDraw.Draw(grid)

        try:
            font = ImageFont.truetype("/System/Library/Fonts/Menlo.ttc", 13)
        except (IOError, OSError):
            try:
                font = ImageFont.truetype("arial.ttf", 12)
            except (IOError, OSError):
                font = ImageFont.load_default()

        for i, render_info in enumerate(renders):
            col = i % self.columns
            row = i // self.columns

            x = col * self.cell_width
            y = row * (self.cell_height + self.label_height)

            if render_info["path"] and os.path.exists(render_info["path"]):
                try:
                    cell_img = Image.open(render_info["path"])
                    cell_img = cell_img.resize(
                        (self.cell_width, self.cell_height),
                        Image.LANCZOS
                    )
                    grid.paste(cell_img, (x, y))
                except Exception:
                    draw.rectangle(
                        [x, y, x + self.cell_width, y + self.cell_height],
                        fill=(40, 20, 20)
                    )
                    draw.text(
                        (x + 10, y + self.cell_height // 2),
                        "Render Failed", fill=(200, 60, 60), font=font
                    )
            else:
                draw.rectangle(
                    [x, y, x + self.cell_width, y + self.cell_height],
                    fill=(30, 30, 40)
                )
                draw.text(
                    (x + 10, y + self.cell_height // 2),
                    "No Render", fill=(100, 100, 120), font=font
                )

            label_y = y + self.cell_height
            draw.rectangle(
                [x, label_y, x + self.cell_width, label_y + self.label_height],
                fill=(10, 10, 14)
            )
            draw.text(
                (x + 8, label_y + 6),
                render_info["name"],
                fill=(0, 212, 255),
                font=font,
            )

        grid.save(output_path, "JPEG", quality=92)
        print(f"[contact_sheet] Saved: {output_path}")
        print(f"[contact_sheet] {total} HDRIs × {self.cell_width}x{self.cell_height} cells")

    def _cleanup_temp_renders(self, renders):
        """Remove temporary per-HDRI render files."""
        for render_info in renders:
            path = render_info.get("path")
            if path and os.path.exists(path) and "_contact_" in path:
                try:
                    os.remove(path)
                except OSError:
                    pass


def _get_scene_viewer():
    """Find the current Houdini scene viewer pane."""
    if not HOU_AVAILABLE:
        return None
    try:
        desktop = hou.ui.curDesktop()
        viewer = desktop.paneTabOfType(hou.paneTabType.SceneViewer)
        return viewer
    except Exception:
        return None
