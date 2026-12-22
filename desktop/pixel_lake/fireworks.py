import math

import numpy as np

from .noise import hash01
from .seasons import day_number
from .sky import EXTRA
from .tools import clamp, smoothstep

SEED = 820


class Fireworks:
    def __init__(self, scene, slots):
        self.settings, self.slots, self.view_up = scene["fireworks"], slots, scene["view_up"]
        self.size = scene["horizon"] + EXTRA, scene["size"][0]
        self.nights = [day_number(date) for date in self.settings["nights"]]
        self.shades = slots.shades("spark_gold")
        self.colors = [slots.sky_family[f"spark_{color}_1"] for color in self.settings["colors"]]
        self.called, self.active = None, False
        self._last = None, None

    def call(self, seconds):
        self.called = seconds

    def advance(self, seconds, date, hour, celebrating, dark):
        tonight = celebrating and date in self.nights and hour * 60 < self.settings["minutes"]
        called = self.called is not None and 0 <= seconds - self.called < self.settings["called_seconds"]
        self.active = dark and (tonight or called)

    def seen_at(self):
        return sum(self.settings["x"]) // 2 if self.active else None

    def paint(self, whole, seconds):
        if self.active:
            glow = self._glow(seconds)[EXTRA - self.view_up:]
            rows, cols = np.nonzero(glow)
            whole[rows, cols] = self._in_the_sky(whole[rows, cols], glow[rows, cols])

    def reflect(self, mirrored, lake, seconds):
        if not self.active:
            return mirrored
        glow = self._glow(seconds)[np.minimum(lake.sky_rows + EXTRA, self.size[0] - 1), lake.cols]
        hit = lake.shows_sky & (glow > 0)
        cells = lake.rows[hit] * self.size[1] + lake.cols[hit]
        mirrored = mirrored.copy()
        mirrored[cells] = self._in_the_sky(mirrored[cells], glow[hit])
        return mirrored

    def _in_the_sky(self, behind, glow):
        return np.where(self.slots.open_sky(behind), glow * self.slots.bands + behind % self.slots.bands, behind)

    def _glow(self, seconds):
        if self._last[0] != seconds:
            glow, every, lasts = np.zeros(self.size, int), self.settings["every"], self.settings["lasts"]
            for number in range(int((seconds - lasts) // every), int(seconds // every) + 1):
                luck = [float(value) for value in hash01(np.arange(6), number, SEED)]
                age = seconds - (number + 0.5 * luck[0]) * every
                if 0 < age < lasts:
                    self._burst(glow, number, age, luck)
            self._last = seconds, glow
        return self._last[1]

    def _burst(self, glow, number, age, luck):
        s, sparks = self.settings, np.arange(self.settings["sparks"])
        x, y = (low + (high - low) * share for (low, high), share in ((s["x"], luck[1]), (s["y"], luck[2])))
        size = s["size"][0] + (s["size"][1] - s["size"][0]) * luck[3]
        turn, reach = hash01(sparks, number, SEED + 1), 1 - 0.8 * hash01(sparks, number, SEED + 2) ** 1.6
        angle = 2 * math.pi * (sparks + turn) / len(sparks)
        strength = smoothstep(clamp(age / s["swell"])) * (1 - (age / s["lasts"]) ** 2)
        for back, share in ((0.6, 0.35), (0.4, 0.5), (0.2, 0.75), (0.0, 1.0)):
            then = max(age - back, 0.05)
            away = size * reach * (1 - math.exp(-1.6 * then))
            cols = np.round(x + away * np.cos(angle)).astype(int)
            rows = np.round(y + 0.85 * away * np.sin(angle) + s["fall"] * then ** 2).astype(int) + EXTRA
            level = np.round(self.shades * strength * share * (0.7 + 0.3 * turn)).astype(int)
            shown = (level > 1) & (rows >= 0) & (rows < self.size[0]) & (cols >= 0) & (cols < self.size[1])
            glow[rows[shown], cols[shown]] = self.colors[int(luck[4] * len(self.colors))] + level[shown] - 1
