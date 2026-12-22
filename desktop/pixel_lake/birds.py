import math

import numpy as np

from .canvas import EMPTY
from .events import planned
from .noise import hash01
from .tools import clamp, inside, smoothstep

KIND = 530
PERCH = 2.0
IN_FRONT = 10 ** 6


class Treetops:
    def __init__(self, land, canvas, in_front):
        standing = np.where(in_front.depth >= 0, in_front.depth, IN_FRONT)
        self.depth = np.where(in_front.layer == EMPTY, canvas.depth, standing)
        found = []
        for z, lift, x, size, kind, _, _ in land.trees():
            if 0 <= x < canvas.width and kind != "bush":
                y = int(land.rows[z, x]) + lift - size
                if 4 < y < canvas.height - 8 and self.depth[y + 2, x] == z:
                    found.append((x, y, z))
        self.places = np.array(found)


class Birds:
    def __init__(self, settings, slots, sprites):
        self.settings, self.slots, self.sprites = settings, slots, sprites
        self.seed, self.called, self._plans = 0, [], {}

    def call(self, seconds):
        self.called = [c for c in self.called if seconds - c[0] < 60] + [(seconds, int(seconds * 100))]

    def flying(self, seconds, season, is_day):
        lasts = self.settings["longest"]
        found = [c for c in self.called if 0 <= seconds - c[0] < lasts]
        times = {"every": self.settings["every"], "chance": season.mix(self.settings["chance"])}
        event = planned(times, KIND, self.seed, seconds, lasts) if is_day else None
        return found + ([event] if event else [])

    def paint(self, picture, flights, seconds, season, treetops):
        for start, number in flights:
            key = season.stage, number
            if key not in self._plans:
                self._plans = {key: self._plan(number, treetops.places)}
            for bird in self._plans[key]:
                self._bird(picture, bird, seconds - start - bird["delay"], treetops.depth, season)

    def _plan(self, number, places):
        def luck(n):
            return float(hash01(number, self.seed, 540 + n))
        close = places[places[:, 2] > self.settings["nearest_row"]]
        start = close[int(luck(0) * len(close))]
        away = np.hypot(places[:, 0] - start[0], (places[:, 1] - start[1]) * 1.5)
        shortest, furthest = self.settings["distance"]
        goals = places[(away > shortest) & (away < furthest) & (places[:, 2] > self.settings["nearest_row"])]
        goal = goals[int(luck(1) * len(goals))]

        def around(place):
            return places[np.abs(places - place).sum(axis=1).argsort(kind="stable")]
        from_trees, to_trees = around(start), around(goal)
        flock = 1 + int(luck(2) ** 1.4 * self.settings["flock"])
        birds = []
        for n in range(flock):
            a, b = from_trees[n].astype(float), to_trees[n].astype(float)
            size = (self._size(a[2]) + self._size(b[2])) / 2
            length = math.hypot(b[0] - a[0], (b[1] - a[1]) * 1.3)
            birds.append({"from": a, "to": b, "delay": n * (0.5 + 0.5 * luck(3 + n)),
                          "time": length / (self.settings["speed"] * (0.5 + 0.7 * size)),
                          "rise": (10 + 16 * luck(8)) * (0.5 + size), "beat": luck(9 + n)})
        return birds

    @staticmethod
    def _size(z):
        return clamp(z / 200)

    def _bird(self, picture, bird, age, depth, season):
        if not -PERCH <= age < bird["time"] + PERCH:
            return
        way = clamp(age / bird["time"])
        smooth = smoothstep(way) * 0.5 + way * 0.5
        x, y, z = bird["from"] + (bird["to"] - bird["from"]) * smooth
        y -= bird["rise"] * math.sin(math.pi * smooth) ** 0.8
        size = "big" if z > 120 else "small"
        if 0 < way < 1:
            beating = way < 0.25 or way > 0.85 or (age * 0.45 + bird["beat"]) % 1 < 0.5
            pose = ("up", "flat", "down", "flat")[int(age * 12 * 0.5 + 4 * bird["beat"]) % 4] if beating else "flat"
            x += 1.5 * math.sin(age * 1.1 + 6 * bird["beat"])
        else:
            pose = "sits"
        shape = self.sprites[f"bird_{size}_{pose}"]
        left, top = round(x) - len(shape[0]) // 2, round(y) - len(shape) // 2
        colors = self.settings["colors"]["snow" if season.snow > 0.5 else "green"]
        for dy, text in enumerate(shape):
            for dx, letter in enumerate(text):
                px, py = left + dx, top + dy
                if letter != "." and inside(picture.shape, py, px) and depth[py, px] <= z + 1:
                    picture[py, px] = self.slots[f"{colors}:{'T' if letter == '1' else 'S'}"]
