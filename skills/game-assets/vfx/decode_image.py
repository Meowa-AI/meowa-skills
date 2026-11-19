"""Decode a local carrier into a header followed by timed RGBA frames."""
import struct
import sys
from pathlib import Path

try:
    from PIL import Image, ImageOps
except ImportError:
    sys.exit("Install Pillow with python3 -m pip install Pillow.")


MAX_FILE_BYTES = 128 * 1024 * 1024
FORMATS = ("PNG", "GIF", "WEBP", "JPEG", "BMP", "AVIF", "ICO")


def decode(path, max_frames, max_pixels):
    if not path.is_file() or path.stat().st_size > MAX_FILE_BYTES:
        raise ValueError("Image input must be a regular file of at most 128 MiB.")
    stream = sys.stdout.buffer
    with Image.open(path, formats=[name for name in FORMATS if name in Image.OPEN]) as image:
        # A PNG's optional fallback image is outside the APNG animation timeline.
        first = int(image.format == "PNG" and bool(image.info.get("default_image")))
        count = getattr(image, "n_frames", 1) - first
        if not 1 <= count <= max_frames:
            raise ValueError(f"Image must contain 1–{max_frames} frames. Use source for an animated image.")
        width, height = image.size
        if not 0 < width <= 8192 or not 0 < height <= 8192 or width * height * count > max_pixels:
            raise ValueError("Image frames exceed the local renderer pixel budget.")
        image.seek(first)
        if count == 1:
            image = ImageOps.exif_transpose(image)
            width, height = image.size
        stream.write(struct.pack("<III", width, height, count))
        for index in range(count):
            if count != 1:
                image.seek(first + index)
            # WebP durations become available on load. Pillow also applies GIF/APNG disposal
            # and blending to reconstruct each full animation frame.
            image.load()
            rgba = image.convert("RGBA")
            if rgba.size != (width, height):
                raise ValueError("All source frames must have the same canvas size.")
            duration = max(1, int(float(image.info.get("duration") or 100) + 0.5))
            stream.write(struct.pack("<I", duration))
            stream.write(rgba.tobytes())


if __name__ == "__main__":
    try:
        Image.init()
        decode(Path(sys.argv[1]), int(sys.argv[2]), int(sys.argv[3]))
    except (OSError, ValueError, Image.DecompressionBombError) as error:
        print(str(error), file=sys.stderr)
        sys.exit(1)
