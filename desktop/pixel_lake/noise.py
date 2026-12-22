import numpy as np

from .tools import smoothstep

MASK = 0xFFFFFFFF


def hash01(ix, iy, seed):
    if type(ix) is int and type(iy) is int and type(seed) is int:
        h = (ix * 374761393 + iy * 668265263 + seed * 1442695041) & MASK
        h = ((h ^ (h >> 13)) * 1274126177) & MASK
        return (h ^ (h >> 16)) / (MASK + 1)
    h = (np.asarray(ix, np.int64) * 374761393 + np.asarray(iy, np.int64) * 668265263
         + seed * 1442695041) & MASK
    h = ((h ^ (h >> 13)) * 1274126177) & MASK
    return (h ^ (h >> 16)) / (MASK + 1)


def smooth_noise(x, y, seed):
    x, y = np.broadcast_arrays(np.asarray(x, float), np.asarray(y, float))
    ix, iy = np.floor(x).astype(np.int64), np.floor(y).astype(np.int64)
    fx, fy = x - ix, y - iy
    fx, fy = smoothstep(fx), smoothstep(fy)
    top = hash01(ix, iy, seed) * (1 - fx) + hash01(ix + 1, iy, seed) * fx
    bottom = hash01(ix, iy + 1, seed) * (1 - fx) + hash01(ix + 1, iy + 1, seed) * fx
    return 2 * (top * (1 - fy) + bottom * fy) - 1


def fractal(x, y, seed, octaves=4):
    total, strength = 0.0, 0.5
    for octave in range(octaves):
        total = total + strength * smooth_noise(x * 2 ** octave, y * 2 ** octave, seed + octave)
        strength /= 2
    return total
