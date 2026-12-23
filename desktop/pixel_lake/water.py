import math

import numpy as np

from .lighting import REFLECTED, REFLECTED_DARK, REFLECTED_LIGHT, SHADED
from .noise import hash01, smooth_noise
from .sky import EXTRA
from .tools import inside


def tint_water(picture, rows, cols, variant, count, visible=None):
    ok = inside(picture.shape, rows, cols)
    rows, cols = rows[ok], cols[ok]
    now = picture[rows, cols] // count
    wet = (now >= REFLECTED) & (now <= REFLECTED_DARK) if visible is None else visible[rows, cols]
    picture[rows[wet], cols[wet]] += (variant - now[wet] % SHADED) * count


class Mirror:
    def __init__(self, scene, is_water, is_sky):
        self.height, self.width = is_water.shape
        starts = np.zeros(is_water.shape, int)
        starts[1:] = (is_water[1:] & ~is_water[:-1]) * np.arange(1, self.height)[:, None]
        shore = np.maximum.accumulate(starts, axis=0)
        counts, total = self._around(is_water), self._around(np.where(is_water, shore, 0))
        shore = np.where(counts > 0, total / np.maximum(counts, 1), shore)

        rows, cols = np.nonzero(is_water)
        depth = rows - shore[rows, cols]
        depth = np.maximum(depth * (1 + 0.10 * smooth_noise(cols / 18, rows / 1.2, 76)), 0)
        source_rows = np.clip(np.round(shore[rows, cols] - 1 - depth * 1.5), 0, self.height - 1).astype(int)
        for _ in range(16):
            wet = is_water[source_rows, cols]
            source_rows = np.where(wet, np.maximum(source_rows - 2, 0), source_rows)

        skyline = np.argmin(is_sky, axis=0) - 1
        sky_rows = scene["horizon"] - (rows - rows.min())
        sky_rows = np.clip(sky_rows, 1 - EXTRA, np.maximum(skyline[cols], 0))
        self.rows, self.cols, self.source_rows, self.sky_rows = rows, cols, source_rows, sky_rows
        self.shows_sky = is_sky[source_rows, cols]

    def _around(self, values, reach=7):
        total = np.cumsum(np.pad(values, ((0, 0), (reach + 1, reach))), axis=1, dtype=int)
        return total[:, 2 * reach + 1:] - total[:, :-2 * reach - 1]

    def mirror(self, picture, sky):
        mirrored = np.zeros(self.height * self.width, int)
        mirrored[self.rows * self.width + self.cols] = np.where(
            self.shows_sky, sky[self.sky_rows + EXTRA, self.cols], picture[self.source_rows, self.cols])
        return mirrored


class Lake:
    def __init__(self, scene, slots, mirror, is_water, visible, mouth):
        self.scene, self.slots, self.settings = scene, slots, scene["water"]
        self.height, self.width = is_water.shape
        self.visible, self.river_mouth, self.mirror = visible, mouth, mirror.mirror
        self.rows, self.cols, self.sky_rows, self.shows_sky = mirror.rows, mirror.cols, mirror.sky_rows, mirror.shows_sky
        self.wet = is_water.ravel()
        self._prepare_surface()

    def _prepare_surface(self):
        rows, cols = np.nonzero(self.visible)
        self.cells = rows * self.width + cols
        self.cell_rows, self.cell_cols = rows, cols
        top = self.scene["ground_top"]
        self.near = np.clip((rows - top) / (self.height - top), 0, 1)
        x, y = cols / (9 + 21 * self.near), rows / 1.35
        one, other = smooth_noise(x, y, 77), smooth_noise(x, y, 78)
        self.shimmer = np.hypot(one, other)
        self.rhythm = np.arctan2(other, one) + rows / 17 + 1.5 * smooth_noise(cols / 80, rows / 30, 79)
        self.at_shore = ~self.visible[np.maximum(rows - 1, 0), cols]
        second = ~self.visible[np.maximum(rows - 2, 0), cols] & ~self.at_shore
        self.surf = second & (smooth_noise(cols / 5, rows / 2, 75) > -0.25)
        wide = (5 + 9 * self.near).astype(int)
        start = (97 * hash01(rows, 0, 74)).astype(int)
        self.stroke = (cols + start) // wide * wide - start + wide // 2
        self.off_center = np.abs(cols - self.stroke) > 1
        drawn = smooth_noise(cols / (9 + 18 * self.near), rows / 1.1, 73)
        self.open_water = drawn + self.settings["clear"][0] + self.settings["clear"][1] * self.near
        self.star_end = (self.slots.sky_family["star_bright"] + 1) * self.slots.bands
        self.tones = {tone: self.slots[f"lake:{tone}"] for tone in ("deep", "plain", "edge")}
        river = self.scene["river"]
        mouth_x, mouth_z = self.river_mouth
        mouth_y = self.scene["ground_top"] + mouth_z
        away = np.hypot(cols - mouth_x, (rows - mouth_y) * 2.2)
        self.mouth = np.nonzero(away < river["reach"])[0]
        self.mouth_away = away[self.mouth]
        self.mouth_grain = hash01(cols[self.mouth] // 2, rows[self.mouth], 81)
        self.foam = np.array([self.slots.further[2][self.slots[f"foam:{side}"]] for side in "SF"])
        self.sparkle = hash01(cols // 2, rows, 80)

    def paint(self, picture, mirrored, sun, seconds, flow=1.0, wind=0.0):
        s = self.settings
        lines = np.arange(self.height)
        near = np.clip((lines - self.scene["ground_top"]) / (self.height - self.scene["ground_top"]), 0, 1)
        turn = 2 * math.pi * seconds / s["sway_seconds"]
        swing = np.sin(lines * 1.9 / (0.7 + 1.1 * near) - turn)
        slide = np.round((0.4 + 2.2 * near) * (0.85 + 0.75 * wind) * swing).astype(int)
        source = np.clip(self.stroke + slide[self.cell_rows], 0, self.width - 1) + self.cell_rows * self.width
        source = np.where(self.wet[source], source, self.cells)
        slots = mirrored[source]
        bands = self.slots.bands
        stars = (slots >= bands) & (slots < self.star_end) & self.off_center
        slots = np.where(stars, slots % bands, slots)

        light = self.shimmer * np.cos(2 * math.pi * seconds / s["shimmer_seconds"] - self.rhythm)
        variant = np.where(light < -0.59 + 0.16 * wind, REFLECTED_DARK, REFLECTED)
        variant[light > 0.66 - 0.16 * wind] = REFLECTED_LIGHT
        plain = self.open_water + 0.35 * light > 0
        if sun:
            spread = (self.cell_cols - sun[0]) / (9 + 45 * self.near)
            chance = s["glitter"] * np.exp(-spread ** 2)
            flash = (self.sparkle * 97 + seconds / s["glitter_seconds"] * (0.7 + 0.6 * self.sparkle)) % 1 < chance
            flash &= slots < self.slots.sky_count
            plain &= ~flash
            slots = np.where(flash, self.slots.sky_family["sun"] * bands + slots % bands, slots)
            variant[flash] = REFLECTED_LIGHT
        slots = np.where(plain, self.tones["plain"], slots)
        slots[self.at_shore], slots[self.surf] = self.tones["deep"], self.tones["edge"]
        self._river_mouth(variant, seconds, flow)
        slots = slots + variant * self.slots.count
        churn = smooth_noise(self.cell_cols[self.mouth] / 1.6, self.cell_rows[self.mouth] / 1.1 + seconds * 0.9, 82)
        white = churn > self.mouth_away / (8 * flow) - 0.7
        slots[self.mouth[white]] = self.foam[(churn[white] > 0.2).astype(int)]
        picture.ravel()[self.cells] = slots

    def _river_mouth(self, variant, seconds, flow):
        wave = np.sin(self.mouth_away * 0.75 - seconds * 1.5)
        left = flow * (1 - self.mouth_away / self.scene["river"]["reach"])
        clear = self.mouth_grain < left
        variant[self.mouth[clear & (wave > 0.55)]] = REFLECTED_LIGHT
        variant[self.mouth[clear & (wave < -0.7)]] = REFLECTED_DARK
