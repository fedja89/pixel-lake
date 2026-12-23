import numpy as np

from .lighting import REFLECTED_DARK, REFLECTED_LIGHT
from .noise import hash01
from .tools import inside
from .water import tint_water

FAR_RING = [[(0, 0)], [(-1, 0), (0, 0), (1, 0)], [(-2, 0), (2, 0)]]
NEAR_RING = [[(0, 0), (0, -1)],
             [(-2, 0), (2, 0), (-1, -1), (0, -1), (1, -1), (-1, 1), (0, 1), (1, 1)],
             [(-4, 0), (4, 0), (-3, -1), (-2, -2), (1, -2), (3, -1), (-3, 1), (-1, 2), (2, 2), (3, 1)]]


class Rain:
    def __init__(self, settings, slots):
        self.settings, self.slots = settings, slots
        self.water = self.hard = self.loose = None

    def settle(self, visible, objects):
        rows, cols = np.nonzero(visible)
        self.water = rows, cols
        if self.loose is None:
            self.loose = hash01(*np.indices(objects.shape), 703) > 0.8
        above = np.zeros(objects.shape, bool)
        above[1:] = objects[:-1]
        self.hard = np.nonzero(objects & (~above | self.loose))

    def paint(self, picture, whole, seconds, amount, wind):
        if amount > 0.02:
            self._rings(picture, seconds, amount)
            self._splashes(picture, seconds, amount)
            for layer in self.settings["layers"]:
                self._streaks(whole, seconds, amount, wind, **layer)

    def _streaks(self, picture, seconds, amount, wind, number, speed, length, color):
        drop = np.arange(round(number * amount))
        height, width = picture.shape
        tall = height + 2 * length
        fallen = seconds * speed * (0.9 + 0.2 * hash01(drop, speed, 700)) + hash01(drop, speed, 701) * tall
        time, y = np.divmod(fallen, tall)
        lean = 0.10 + 0.55 * wind
        x = hash01(drop, time.astype(int) + speed, 702) * (width + lean * tall) - lean * tall + lean * y
        for k in range(length):
            px, py = np.round(x - lean * k).astype(int), (y - k).astype(int)
            ok = inside(picture.shape, py, px)
            picture[py[ok], px[ok]] = self.slots[f"{color}:{'F' if k < length // 2 else 'S'}"]

    def _rings(self, picture, seconds, amount):
        rows, cols = self.water
        if not len(rows):
            return
        drop, lasts = np.arange(round(self.settings["rings"] * amount)), self.settings["ring_seconds"]
        clock = seconds / lasts + hash01(drop, 0, 704)
        time, stage = clock.astype(int), (clock % 1 * 3).astype(int)
        place = (hash01(drop, time, 705) * len(rows)).astype(int)
        y, x = rows[place], cols[place]
        near = (y - 150) / 190 > 0.25 + 0.3 * hash01(drop, time, 706)
        for shapes, which in ((FAR_RING, ~near), (NEAR_RING, near)):
            for step, shape in enumerate(shapes):
                mine = which & (stage == step)
                for dx, dy in shape:
                    tint_water(picture, y[mine] + dy, x[mine] + dx,
                               REFLECTED_LIGHT if dy <= 0 else REFLECTED_DARK, self.slots.count)

    def _splashes(self, picture, seconds, amount):
        rows, cols = self.hard
        drop, time = np.arange(round(self.settings["splashes"] * amount)), int(seconds * 8)
        place = (hash01(drop, time, 707) * len(rows)).astype(int)
        up = (hash01(drop, time, 708) > 0.5).astype(int)
        picture[np.maximum(rows[place] - up, 0), cols[place]] = self.slots["rain:T"]


class Snowfall:
    def __init__(self, settings, slots):
        self.settings, self.slots = settings, slots

    def paint(self, picture, seconds, amount, wind):
        if amount > 0.02:
            for layer in self.settings["flakes"]:
                self._flakes(picture, seconds, amount, wind, **layer)

    def _flakes(self, picture, seconds, amount, wind, number, speed, size, color):
        flake = np.arange(round(number * amount))
        luck = hash01(flake, speed, 710)
        tall, wide = picture.shape[0] + 4, picture.shape[1] + 40
        fallen = seconds * speed * (0.75 + 0.5 * luck) + hash01(flake, speed, 711) * tall
        time, y = np.divmod(fallen, tall)
        sway = (1 + 2.5 * size * luck) * np.sin(seconds * (0.5 + 0.7 * luck) + 40 * luck)
        x = hash01(flake, time.astype(int) + speed, 712) * wide + sway + y * 1.4 * wind
        px, py = np.round(x % wide - 20).astype(int), y.astype(int)
        for dx, dy in ((0, 0), (1, 0), (0, 1), (1, 1))[:size * size]:
            ok = inside(picture.shape, py + dy, px + dx)
            picture[py[ok] + dy, px[ok] + dx] = self.slots[f"{color}:0"]
