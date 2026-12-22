import math

import numpy as np

from .canvas import EMPTY
from .noise import hash01, smooth_noise


def _random(seed, *key):
    return float(hash01(key[0], key[1] if len(key) > 1 else 0, seed * 37 + 11))


class _Sketch:
    def __init__(self, size, wide):
        self.size, self.height, self.width = size, size + 1, int(size * wide) | 1
        self.middle = self.width // 2
        self.yy, self.xx = np.mgrid[0:self.height, 0:self.width]
        self.names, self.tones = [None], np.zeros((self.height, self.width), int)

    def put(self, where, name):
        if name not in self.names:
            self.names.append(name)
        self.tones[where] = self.names.index(name)

    def finish(self, slots):
        table = np.array([EMPTY] + [slots[name] for name in self.names[1:]])
        return table[self.tones]


def _shade(sketch, where, light, side, material, grain):
    light = light + grain
    sketch.put(where & (light <= -0.42), f"{material}:D")
    sketch.put(where & (light > -0.42) & (light <= -0.06), f"{material}:S")
    lit = where & (light > -0.06)
    sketch.put(lit, f"{material}:F")
    sketch.put(lit & (light > 0.16) & (side < -0.12), f"{material}:L")
    sketch.put(lit & (light > 0.16) & (side > 0.12), f"{material}:R")
    sketch.put(where & (light > 0.60), f"{material}:T")


def _limb(sketch, start, end, thick, bark):
    size, mid, base = sketch.size, sketch.middle, sketch.height - 1
    (x0, y0), (x1, y1) = start, end
    ax, ay, bx, by = mid + x0 * size, base - y0 * size, mid + x1 * size, base - y1 * size
    along = ((sketch.xx - ax) * (bx - ax) + (sketch.yy - ay) * (by - ay)) / max((bx - ax) ** 2 + (by - ay) ** 2, 1e-6)
    along = np.clip(along, 0, 1)
    offset = np.hypot(sketch.xx - ax - along * (bx - ax), sketch.yy - ay - along * (by - ay))
    half = np.maximum(thick * size * (1 - 0.55 * along) / 2, 0.5)
    inside = offset <= half
    sketch.put(inside, f"{bark}:F")
    sketch.put(inside & (sketch.xx > ax + along * (bx - ax) + half * 0.2), f"{bark}:S")
    if bark == "birch_bark":
        sketch.put(inside & (hash01(sketch.xx // 2, sketch.yy, 5) > 0.80), "trunk:S")


CROWNS = {
    "beech": dict(wide=0.29, tall=0.35, clumps=30, clump=0.115, trunk=0.055, bare=0.20),
    "oak":   dict(wide=0.37, tall=0.30, clumps=34, clump=0.115, trunk=0.080, bare=0.22),
    "bush":  dict(wide=0.52, tall=0.36, clumps=12, clump=0.200, trunk=0.030, bare=0.02),
    "birch": dict(wide=0.18, tall=0.37, clumps=28, clump=0.085, trunk=0.038, bare=0.24),
}


def leafy(slots, kind, size, seed, leaves=True, shape=None):
    material = kind + ("", "_early", "_late")[seed // 2 % 3]
    shape = CROWNS[shape or kind]
    sketch = _Sketch(size, shape["wide"] * 2 + 0.22)
    bark = "birch_bark" if kind == "birch" else "trunk"
    center = 1 - shape["tall"] - shape["clump"] * 0.95

    lean = (_random(seed, 1) - 0.5) * 0.06
    _limb(sketch, (0, 0), (lean, center + (0.25 if not leaves else 0)), shape["trunk"], bark)
    for i in range(7 if not leaves else 4):
        angle = math.pi * (0.16 + 0.68 * (i + _random(seed, 2, i) * 0.6) / (7 if not leaves else 4))
        start = shape["bare"] + 0.22 * _random(seed, 3, i)
        reach = shape["wide"] * (1.0 if not leaves else 0.62) * (1.0 + 0.5 * math.sin(angle))
        tip = (lean * start + math.cos(angle) * reach, start + math.sin(angle) * reach * 1.1)
        _limb(sketch, (lean * start, start), tip, shape["trunk"] * 0.45, bark)
        if not leaves:
            for fork in (-0.45, 0.4):
                end = (tip[0] + math.cos(angle + fork) * reach * 0.45, tip[1] + math.sin(angle + fork) * reach * 0.45)
                _limb(sketch, tip, end, shape["trunk"] * 0.2, bark)
    if not leaves:
        return sketch.finish(slots)

    clumps = []
    for i in range(shape["clumps"]):
        far = math.sqrt((i + 0.5) / shape["clumps"])
        turn = i * 2.39996 + seed
        x = math.cos(turn) * far * shape["wide"] + (_random(seed, 4, i) - 0.5) * 0.06
        y = math.sin(turn) * far * shape["tall"] * (0.80 if math.sin(turn) < 0 else 1.0)
        radius = shape["clump"] * (0.75 + 0.5 * _random(seed, 5, i)) * (1.12 - 0.30 * far)
        clumps.append((y - 0.25 * (1 - far), x, y, radius, i))
    clumps.sort(key=lambda clump: -clump[0])

    base, leaf = sketch.height - 1, max(1.0, size / 34)
    number = np.array([clump[4] for clump in clumps])[:, None, None]
    edges = 0.34 * smooth_noise(sketch.xx / leaf / 1.3, sketch.yy / leaf / 1.3, seed * 7 + number)
    grains = 0.42 * smooth_noise(sketch.xx / leaf / 1.1, sketch.yy / leaf / 0.8, seed * 5 + number + 90)
    for (_, cx, cy, radius, i), edge, grain in zip(clumps, edges, grains):
        mx, my, r = sketch.middle + cx * size, base - (center + cy) * size, max(radius * size, 1.2)
        dx, dy = (sketch.xx - mx) / r, (sketch.yy - my) / (r * 0.86)
        inside = np.hypot(dx, dy) < 1 + edge
        if not inside.any():
            continue
        light = -0.95 * dy + 0.06 + 0.50 * cy / shape["tall"]
        side = dx * 0.6 + cx / shape["wide"] * 0.7
        _shade(sketch, inside, light, side, material, grain)
    return sketch.finish(slots)


CONIFERS = {
    "spruce": dict(wide=0.215, whorls=9, hang=0.50, bare=0.05, ragged=0.45),
    "fir":    dict(wide=0.245, whorls=8, hang=0.28, bare=0.07, ragged=0.40),
    "christmas": dict(wide=0.250, whorls=8, hang=0.36, bare=0.05, ragged=0.30),
    "larch":  dict(wide=0.225, whorls=8, hang=0.15, bare=0.10, ragged=0.65),
}


def conifer(slots, kind, size, seed):
    tips = kind if kind == "larch" else f"{kind}_tip"
    shape = CONIFERS[kind]
    sketch = _Sketch(size, shape["wide"] * 2 + 0.14)
    _limb(sketch, (0, 0), (0, 0.8), 0.045, "trunk")
    whorls = max(4, round(shape["whorls"] * min(1, size / 34)))
    crown, bough_width = (1 - shape["bare"]) * size, max(2.0, size / 13)
    middle = sketch.middle

    for n in range(whorls, -1, -1):
        t = (n + 0.55) / (whorls + 0.55)
        y0 = crown * max(0, (n - 0.75) / (whorls + 0.55))
        lean = (_random(seed, 6, n) - 0.5) * bough_width * 0.5
        dx = sketch.xx - middle - (lean if n < whorls else 0)
        bough = np.floor(dx / bough_width + 0.5 + _random(seed, 7, n)).astype(int)
        reach = hash01(bough, n, seed + 40)
        half = shape["wide"] * size * t ** 0.92 * (1 - shape["ragged"] * 0.5 * reach) + 0.5
        across = dx / bough_width + 0.5 + _random(seed, 7, n) - bough - 0.5
        deep = crown / (whorls + 0.55) * (1.55 + 0.35 * reach)
        bottom = y0 + deep + np.abs(dx) * shape["hang"] - np.abs(across) * bough_width * 0.95
        top = y0 + np.abs(dx) * (shape["hang"] + 0.35) * 0.72
        down = np.clip((sketch.yy - top) / np.maximum(bottom - top, 1), 0, 1)
        inside = (np.abs(dx) <= half * (0.42 + 0.58 * down) + 0.3) & (sketch.yy >= top - 0.5) & (sketch.yy <= bottom)
        if not inside.any():
            continue
        needles = 0.20 * (2 * hash01(sketch.xx, sketch.yy, seed + 60) - 1)
        light = -0.80 + 1.45 * down - 0.50 * np.abs(across) * 2 * (1 - 0.6 * down) + 0.25 * (1 - t)
        light = light + 0.30 * np.abs(dx) / np.maximum(half, 1)
        side = dx / np.maximum(half, 1)
        _shade(sketch, inside, light, side, kind, needles)
        _shade(sketch, inside & (down > 0.35) & (light + needles > 0.12), light, side, tips, needles)
    sketch.put((sketch.xx == middle) & (sketch.yy < max(2, size * 0.05)), f"{tips}:T")
    return sketch.finish(slots)


def drops_leaves(kind, size, seed):
    return kind in CROWNS and kind != "bush" and size >= 16 and seed % 2 == 0


def tree(slots, kind, size, seed, leaves=True):
    if kind == "bush":
        return leafy(slots, ("oak", "beech", "birch")[seed % 3], size, seed, shape="bush")
    if kind in CROWNS:
        return leafy(slots, kind, size, seed, leaves=leaves)
    return conifer(slots, kind, size, seed)
