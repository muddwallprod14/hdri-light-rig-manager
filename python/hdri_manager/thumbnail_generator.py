"""
Thumbnail Generator — creates low-res JPEG previews of HDRI environment maps.

Supports two backends:
  1. OpenImageIO (oiio) — industry standard, available in most DCC environments
  2. Pillow (PIL) — fallback for environments without oiio

The generator reads .exr/.hdr files, tonemaps them, and outputs small
JPEG thumbnails for the Qt panel's HDRI browser grid.
"""

import os
import math
from typing import Optional

THUMBNAIL_WIDTH = 256
THUMBNAIL_HEIGHT = 128
JPEG_QUALITY = 85


def generate_thumbnail(
    hdri_path: str,
    output_path: str,
    width: int = THUMBNAIL_WIDTH,
    height: int = THUMBNAIL_HEIGHT,
) -> bool:
    """
    Generate a JPEG thumbnail from an HDRI file.
    Tries OpenImageIO first, falls back to Pillow.
    Returns True on success.
    """
    if not os.path.isfile(hdri_path):
        return False

    os.makedirs(os.path.dirname(output_path), exist_ok=True)

    if _try_oiio(hdri_path, output_path, width, height):
        return True

    if _try_pillow(hdri_path, output_path, width, height):
        return True

    print(f"[thumbnail] Could not generate thumbnail for {hdri_path}")
    print("[thumbnail] Install OpenImageIO or Pillow for HDRI thumbnail support.")
    return False


def generate_thumbnails_for_library(library):
    """
    Generate missing thumbnails for all entries in an HDRILibrary.
    Returns count of thumbnails generated.
    """
    generated = 0
    missing = library.entries_missing_thumbnails()

    for entry in missing:
        name = os.path.splitext(entry.filename)[0]
        thumb_path = os.path.join(library.thumbnail_dir, f"{name}.jpg")

        if generate_thumbnail(entry.filepath, thumb_path):
            entry.thumbnail_path = thumb_path
            generated += 1

    return generated


def _try_oiio(hdri_path, output_path, width, height) -> bool:
    """Generate thumbnail using OpenImageIO."""
    try:
        import OpenImageIO as oiio
    except ImportError:
        return False

    try:
        buf = oiio.ImageBuf(hdri_path)
        if buf.has_error:
            return False

        spec = buf.spec()

        # Resize to thumbnail dimensions
        dst = oiio.ImageBuf(
            oiio.ImageSpec(width, height, 3, oiio.FLOAT)
        )
        oiio.ImageBufAlgo.resize(dst, buf)

        # Tonemap HDR to LDR (simple Reinhard)
        # Clamp negatives, apply exposure, then Reinhard curve
        oiio.ImageBufAlgo.clamp(dst, dst, values=(0.0, 0.0, 0.0))

        pixel_data = dst.get_pixels(oiio.FLOAT)
        if pixel_data is not None:
            for i in range(len(pixel_data)):
                for j in range(len(pixel_data[i])):
                    for k in range(min(3, len(pixel_data[i][j]))):
                        v = pixel_data[i][j][k]
                        pixel_data[i][j][k] = v / (1.0 + v)

            dst.set_pixels(oiio.ROI.All, pixel_data)

        # Apply sRGB gamma
        oiio.ImageBufAlgo.pow(dst, dst, values=(1.0/2.2, 1.0/2.2, 1.0/2.2))

        # Convert to 8-bit and save as JPEG
        dst_8bit = oiio.ImageBuf(
            oiio.ImageSpec(width, height, 3, oiio.UINT8)
        )
        oiio.ImageBufAlgo.copy(dst_8bit, dst)

        dst_8bit.specmod().attribute("CompressionQuality", JPEG_QUALITY)
        dst_8bit.write(output_path)

        return not dst_8bit.has_error

    except Exception as e:
        print(f"[thumbnail] oiio error: {e}")
        return False


def _try_pillow(hdri_path, output_path, width, height) -> bool:
    """Generate thumbnail using Pillow (limited HDR support)."""
    try:
        from PIL import Image
        import struct
    except ImportError:
        return False

    ext = os.path.splitext(hdri_path)[1].lower()

    try:
        if ext == ".hdr":
            img = _read_rgbe_with_pillow(hdri_path, width, height)
        else:
            try:
                img = Image.open(hdri_path)
                img = img.convert("RGB")
                img = img.resize((width, height), Image.LANCZOS)
            except Exception:
                return False

        if img is None:
            return False

        img.save(output_path, "JPEG", quality=JPEG_QUALITY)
        return True

    except Exception as e:
        print(f"[thumbnail] Pillow error: {e}")
        return False


def _read_rgbe_with_pillow(filepath, width, height):
    """
    Basic Radiance .hdr (RGBE) reader with Reinhard tonemap.
    Produces a Pillow Image suitable for JPEG output.
    """
    try:
        from PIL import Image
        import struct
        import re

        with open(filepath, "rb") as f:
            header = b""
            while True:
                line = f.readline()
                header += line
                if line.strip() == b"":
                    break

            resolution_line = f.readline().decode("ascii").strip()
            match = re.match(r"-Y\s+(\d+)\s+\+X\s+(\d+)", resolution_line)
            if not match:
                return None

            img_height = int(match.group(1))
            img_width = int(match.group(2))

            pixels = []
            for y in range(img_height):
                scanline = _read_hdr_scanline(f, img_width)
                if scanline is None:
                    return None
                pixels.append(scanline)

        img = Image.new("RGB", (img_width, img_height))
        for y, row in enumerate(pixels):
            for x, (r, g, b) in enumerate(row):
                tr = int(_reinhard_byte(r))
                tg = int(_reinhard_byte(g))
                tb = int(_reinhard_byte(b))
                img.putpixel((x, y), (tr, tg, tb))

        img = img.resize((width, height), Image.LANCZOS)
        return img

    except Exception:
        return None


def _read_hdr_scanline(f, width):
    """Read a single RLE-encoded scanline from a Radiance .hdr file."""
    import struct

    marker = f.read(4)
    if len(marker) < 4:
        return None

    if marker[0] == 2 and marker[1] == 2:
        scanline_width = (marker[2] << 8) | marker[3]
        if scanline_width != width:
            return None

        channels = [[], [], [], []]
        for ch in range(4):
            collected = 0
            while collected < width:
                byte = f.read(1)
                if not byte:
                    return None
                count_byte = byte[0]
                if count_byte > 128:
                    run_len = count_byte - 128
                    val = f.read(1)
                    if not val:
                        return None
                    channels[ch].extend([val[0]] * run_len)
                    collected += run_len
                else:
                    data = f.read(count_byte)
                    if len(data) < count_byte:
                        return None
                    channels[ch].extend(data)
                    collected += count_byte

        result = []
        for x in range(width):
            r_byte = channels[0][x]
            g_byte = channels[1][x]
            b_byte = channels[2][x]
            e_byte = channels[3][x]

            if e_byte == 0:
                result.append((0.0, 0.0, 0.0))
            else:
                scale = math.ldexp(1.0, e_byte - 128 - 8)
                result.append((r_byte * scale, g_byte * scale, b_byte * scale))
        return result

    return None


def _reinhard_byte(v):
    """Reinhard tonemap a single HDR float value to 0-255."""
    mapped = v / (1.0 + v)
    gamma = pow(max(0.0, mapped), 1.0 / 2.2)
    return max(0, min(255, int(gamma * 255)))
