import math

import numpy as np

from .lighting import REFLECTED
from .noise import hash01
from .sky import EXTRA
from .tools import inside


class Lightning:
    def __init__(self, settings, scene, slots):
        self.settings, self.slots = settings["lightning"], slots
        self.width, self.height = scene["size"]
        self.horizon, self.view_up, self.seed = scene["horizon"], scene["view_up"], 0
        self._bolt = None, None, None

    def _flash(self, seconds, storm):
        every = self.settings["every"]
        part = int(seconds // every)
        age = seconds - (part + 0.33 * float(hash01(part, self.seed, 720))) * every
        lasts = self.settings["swell"] + self.settings["fade"]
        return (age, part) if 0 <= age < lasts and hash01(part, self.seed, 721) < storm else None

    def glow(self, seconds, storm):
        flash = self._flash(seconds, storm) if storm > 0.02 else None
        if not flash:
            return 0.0
        age, number = flash
        swell, fade = self.settings["swell"], self.settings["fade"]
        shape = age / swell if age < swell else (1 - (age - swell) / fade) ** 2
        strength = 0.65 + 0.35 * float(hash01(number, self.seed, 722))
        return math.sin(math.pi / 2 * shape) * strength * self.settings["strength"]

    def paint(self, picture, seconds, storm, place):
        flash = self._flash(seconds, storm) if storm > 0.02 else None
        if not flash or hash01(flash[1], self.seed, 723) > self.settings["bolts"]:
            return
        number = flash[1], id(place)
        if self._bolt[0] != number:
            sky = self._draw_bolt(flash[1])
            land = np.zeros((self.height, self.width), int)
            in_lake = place.lake.mirror(land, sky).reshape(land.shape) > 0
            self._bolt = (number, np.nonzero((sky[EXTRA:] > 0) & place.open_sky),
                          np.nonzero(in_lake & place.lake.visible))
        _, above, below = self._bolt
        picture[above] = self.slots["bolt:0"]
        picture[below] = self.slots["bolt:0"] + REFLECTED * self.slots.count

    def _draw_bolt(self, number):
        sky = np.zeros((self.height + EXTRA, self.width), int)
        luck = [float(value) for value in hash01(np.arange(12), number, self.seed + 724)]
        start = 60 + luck[0] * (self.width - 120), 12 + 22 * luck[1]
        self._branch(sky, start[0], start[1] - self.view_up, self.horizon + 30, 16 * (luck[2] - 0.5), number, 0)
        return sky

    def _branch(self, sky, x, y, bottom, drift, number, arm):
        step = 0
        while y < bottom:
            turn, long, fork = (float(hash01(step, number * 9 + arm, 725 + n)) for n in range(3))
            zigzag = (1 if (step + number) % 2 else -1) * (2 + 8 * turn)
            nx, ny = x + zigzag + drift / 8, y + 3 + 7 * long
            for t in np.linspace(0, 1, 12):
                column, row = round(x + (nx - x) * t), round(y + (ny - y) * t) + EXTRA
                if inside(sky.shape, row, column):
                    sky[row, column] = 1
            x, y, step = nx, ny, step + 1
            if arm == 0 and fork > 0.72 and step < 9:
                side = 1 if turn > 0.5 else -1
                self._branch(sky, x, y, y + 14 + 26 * long, side * 46, number, step)
