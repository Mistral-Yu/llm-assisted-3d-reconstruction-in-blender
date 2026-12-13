"""Perceptual color difference ΔE_OK on matched 8-bit display sRGB images (D65)."""

import numpy as np

# sRGB to linear light, then the Oklab transform. Keep the native L = 0..1 scale.
# See CSS Color 4, ΔEOK: https://www.w3.org/TR/css-color-4/
_codes = np.arange(256, dtype=np.float32) / 255
_LINEAR = np.where(_codes <= .04045, _codes / 12.92, ((_codes + .055) / 1.055) ** 2.4)
_LMS = np.array([[.4122214708, .5363325363, .0514459929],
                 [.2119034982, .6806995451, .1073969566],
                 [.0883024619, .2817188376, .6299787005]], dtype=np.float32)
_LAB = np.array([[.2104542553, .7936177850, -.0040720468],
                 [1.9779984951, -2.4285922050, .4505937099],
                 [.0259040371, .7827717662, -.8086757660]], dtype=np.float32)


def oklab(rgb):
    """Convert H x W x 3 codes to channel-first Oklab for the reducers."""
    if rgb.dtype != np.uint8 or rgb.ndim != 3 or rgb.shape[-1] != 3:
        raise ValueError("Expected 8-bit display sRGB")
    # Work channel-wise to avoid launching a tiny matrix product per scanline.
    r, g, b = (_LINEAR[channel] for channel in np.moveaxis(rgb, -1, 0))
    l, m, s = (np.cbrt(u*r + v*g + w*b) for u, v, w in _LMS)
    return np.stack([u*l + v*m + w*s for u, v, w in _LAB])


def differences(photo, render):
    """Return signed L, a, b and unsigned ab-plane and total distances in image order."""
    if photo.shape != render.shape or photo.ndim != 3:
        raise ValueError("Expected matching H x W x 3 sRGB images")
    h, w = photo.shape[:2]
    maps = np.empty((5, h, w), dtype=np.float32)
    # Bound temporary RGB and LMS arrays on native resolution photos.
    rows = max(1, 131072 // w)
    for y in range(0, h, rows):
        band = slice(y, y + rows)
        delta = oklab(render[band]) - oklab(photo[band])
        maps[:3, band] = delta
        light, a, b, ab, distance = maps[:, band]
        np.sqrt(a*a + b*b, out=ab)
        np.sqrt(light*light + ab*ab, out=distance)
    return maps


def summarize(maps, valid):
    count = int(valid.sum())
    complete = count == valid.size

    def mean(x):
        if not count:
            return None
        return float(np.mean(x, dtype=np.float64, where=True if complete else valid))

    light, a, b, ab, distance = maps
    return dict(pixels=count, delta_e_ok=mean(distance), mean_abs_delta_l=mean(np.abs(light)),
                mean_ab_distance=mean(ab), bias_l=mean(light), bias_a=mean(a), bias_b=mean(b))
