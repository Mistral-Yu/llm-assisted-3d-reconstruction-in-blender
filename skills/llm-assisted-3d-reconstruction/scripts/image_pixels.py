"""Read the skill's 8-bit photo, render and mask inputs."""

import numpy as np
from PIL import Image


def load_pixels(path, *, mask=False, size=None):
    with Image.open(path) as image:
        if size is not None and image.size != size:
            raise ValueError(f"{path}: expected {size}, got {image.size}")
        if mask:
            if image.mode not in ("1", "L"):
                raise ValueError(f"{path}: expected a binary or 8-bit grayscale mask")
            return np.asarray(image.convert("L")) >= 128
        if image.mode in ("RGBA", "LA") and image.getchannel("A").getextrema() != (
            255,
            255,
        ):
            raise ValueError(
                f"{path}: composite transparency onto the comparison background first"
            )
        if image.mode not in ("RGB", "RGBA", "L", "LA"):
            raise ValueError(f"{path}: supply an opaque, 8-bit RGB or grayscale image")
        return np.array(image.convert("RGB"))
