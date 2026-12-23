import math

import numpy as np

from .events import planned
from .lighting import REFLECTED_DARK, REFLECTED_LIGHT
from .noise import hash01
from .tools import inside
from .water import tint_water

JUMP_SECONDS, RING_SECONDS = 1.2, 4.0
RISE, STAY, SINK, DUCK = 2.5, 16.0, 2.5, 0.35
VISIT = RISE + STAY + SINK
KINDS = {"ring": 400, "jump": 410, "visitor": 420}


class LakeLife:
    def __init__(self, scene, slots, sprites):
        self.settings, self.slots, self.sprites = scene["lake_life"], slots, sprites
        self.seed = 0
        self.visible = None
        self.called = []
        self.visitor, self.last_visit = None, None

    def settle(self, visible):
        if self.visible is not None and np.array_equal(visible, self.visible):
            return
        self.visitor = None
        beside = np.logical_and.reduce([np.roll(visible, dx, 1) for dx in (-14, -7, 0, 7, 14)])
        free = np.logical_and.reduce([np.roll(beside, dy, 0) for dy in range(-12, 8)])
        rows, cols = np.nonzero(free)
        places = np.stack([cols, rows], axis=1)
        self.visible = visible
        self.places, self.near_places = places, places[rows > self.settings["near_row"]]

    def call(self, what, seconds):
        if self.visible is None:
            return
        number = int(seconds * 100)
        if what == "visitor":
            self._arrive(seconds, number)
        else:
            self.called = [c for c in self.called if seconds - c[1] < 10] + [(what, seconds, number)]

    def paint(self, picture, seconds, mouse, man):
        for what, start, number in self._happening(seconds):
            age = seconds - start
            if what == "ring":
                x, y = self._place(self.places, number, 1)
                self.rings(picture, x, y, age, 0.7)
            elif what == "jump":
                self._jump(picture, age, number)
        self._visitor(picture, seconds, mouse, man)

    def busy(self, seconds):
        return bool(self.visitor or self._happening(seconds) or self._planned("visitor", seconds, VISIT))

    def _happening(self, seconds):
        found = [c for c in self.called if 0 <= seconds - c[1] < 10]
        for what in ("ring", "jump"):
            found += self._planned(what, seconds, 10)
        return found

    def _planned(self, what, seconds, lasts):
        event = planned(self.settings[what], KINDS[what], self.seed, seconds, lasts)
        return [(what, *event)] if event else []

    def _place(self, places, number, salt):
        x, y = places[int(hash01(number, self.seed, 430 + salt) * len(places))]
        return int(x), int(y)

    def rings(self, picture, x, y, age, strength=1.0):
        if not 0 <= age < RING_SECONDS:
            return
        size = 0.45 + 0.75 * (y - 150) / 180
        for delay in (0.0, 0.8):
            radius = (1 + 5.5 * (age - delay)) * size * strength
            if age < delay or radius < 1:
                continue
            angles = np.linspace(0, 2 * math.pi, int(8 * radius) + 8)
            left = 1 - age / RING_SECONDS
            angles = angles[hash01(np.arange(len(angles)) // 3, int(x), 440) < left * 1.5]
            cols = np.round(x + radius * np.cos(angles)).astype(int)
            rows = np.round(y + radius * 0.36 * np.sin(angles)).astype(int)
            tint_water(picture, rows + 1, cols, REFLECTED_DARK, self.slots.count, self.visible)
            tint_water(picture, rows, cols, REFLECTED_LIGHT, self.slots.count, self.visible)

    def _drops(self, picture, x, y, age):
        if 0 <= age < 0.5:
            for n in range(5):
                side = (n - 2) * 1.4
                height = 14 * age * (0.6 + 0.2 * (n % 3)) - 34 * age ** 2
                if height > 0:
                    self._dot(picture, round(x + side * (1 + 2 * age)), round(y - height), "splash:T")

    def _dot(self, picture, x, y, name):
        if inside(picture.shape, y, x) and self.visible[y, x]:
            picture[y, x] = self.slots[name]

    def _sprite(self, picture, rows, x, y, flipped=False):
        for dy, text in enumerate(rows):
            for dx, letter in enumerate(reversed(text) if flipped else text):
                if letter != ".":
                    self._dot(picture, x + dx, y + dy, self.sprites["keys"][letter])

    def _jump(self, picture, age, number):
        x, y = self._place(self.near_places, number, 2)
        left = hash01(number, self.seed, 433) < 0.5
        direction, span, high = -1 if left else 1, 13, 10
        self.rings(picture, x, y, age, 0.8)
        self.rings(picture, x + direction * span, y, age - JUMP_SECONDS)
        self._drops(picture, x, y, age)
        self._drops(picture, x + direction * span, y, age - JUMP_SECONDS)
        way = age / JUMP_SECONDS
        if 0 < way < 1:
            pose = "fish_up" if way < 0.34 else "fish_flat" if way < 0.66 else "fish_down"
            rows = self.sprites[pose]
            middle_x, middle_y = x + direction * span * way, y - high * 4 * way * (1 - way)
            top = round(middle_y - len(rows) / 2)
            rows = rows[:max(0, y - top + 1)]
            self._sprite(picture, rows, round(middle_x - len(rows[0]) / 2) if rows else 0, top, left)

    def _arrive(self, seconds, number, scares=0):
        self.visitor = {"start": seconds, "place": self._place(self.near_places, number, 3),
                        "number": number, "scared": None, "scares": scares}

    def _visitor(self, picture, seconds, mouse, man):
        for _, _, number in self._planned("visitor", seconds, VISIT):
            if number != self.last_visit:
                self.last_visit = number
                if not self.visitor:
                    self._arrive(seconds, number)
        if not self.visitor:
            return
        v = self.visitor
        (x, y), age, body = v["place"], seconds - v["start"], self.sprites["visitor"]
        width, height = len(body[0]), len(body)
        if age < 0:
            return
        close = mouse and math.hypot(mouse[0] - x, mouse[1] - y + 4) < self.settings["shy"]
        if v["scared"] is None and close and age > 0.5:
            v["scared"] = seconds
        up = min(1, age / RISE, (VISIT - age) / SINK)
        if v["scared"] is not None:
            up = min(up, 1 - (seconds - v["scared"]) / DUCK)
            if seconds - v["scared"] > RING_SECONDS:
                if v["scares"] == 0:
                    self._arrive(seconds + 2, v["number"] + 1, scares=1)
                else:
                    self.visitor = None
                return
            self.rings(picture, x, y, seconds - v["scared"])
        elif age > VISIT + RING_SECONDS:
            self.visitor = None
            return
        self.rings(picture, x, y, age, 0.9)
        self.rings(picture, x, y, age - (RISE + STAY + 1.5), 0.9)
        shown = round(height * max(0.0, up) ** 0.7)
        if not shown:
            return
        left, top = x - width // 2, y - shown + 1
        around = np.arange(left - 2, left + width + 2)
        tint_water(picture, np.full(around.shape, y + 1), around, REFLECTED_DARK, self.slots.count, self.visible)
        self._sprite(picture, body[:shown], left, top)
        self._eyes(picture, left, top, shown, age, mouse or man)

    def _eyes(self, picture, left, top, shown, age, target):
        blink = (age + 1.2) % 5.2 < 0.22
        for eye in self.settings["eyes"]:
            x, y = left + eye[0], top + eye[1]
            dx, dy = target[0] - x, target[1] - y
            far = math.hypot(dx, dy) or 1
            look = [0 if abs(d / far) < 0.38 else int(math.copysign(1, d)) for d in (dx, dy)]
            for row in range(-1, 2):
                for column in range(-1, 2):
                    if eye[1] + row >= shown:
                        continue
                    if blink:
                        self._dot(picture, x + column, y + row, "alien:S" if row < 1 else "alien:D")
                    elif [column, row] == look:
                        self._dot(picture, x + column, y + row, "pupil:F")
