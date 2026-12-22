import math

import numpy as np

from .canvas import EMPTY, Canvas
from .events import planned
from .landmarks import door_path
from .noise import hash01
from .tools import clamp

ACTIONS = {
    "sip": [[0, "half", 0, 0], [1.2, "half", -1, 0], [2.4, "up", 0, 0], [4.6, "half", 0, 0],
            [6.6, "up", 0, 0], [8.4, "half", 0, 0], [9.6, "rest", 0, 0]],
    "wrist": [[0, "rest", -1, 0], [0.8, "wrist", -1, 0], [6.0, "rest", -1, 0], [6.8, "rest", 0, 0]],
    "stretch": [[0, "rest", 0, 1], [0.8, "stretch", 0, 1], [4.6, "rest", 0, 1], [5.4, "rest", 0, 0]],
    "hat": [[0, "hat", 0, 0], [1.4, "hat", 0, 1], [2.4, "hat", 0, 0], [3.4, "rest", 0, 0]],
    "look": [[0, "rest", 1, 0], [4.5, "rest", 0, 0], [5.5, "rest", -1, 0], [10, "rest", 0, 0]],
}
IDLE, BITE, THOUGHT = 550, 560, 580
ACTION_SECONDS, BITE_SECONDS, RING_SECONDS = 11, 3.0, 4.0


class Fisherman:
    def __init__(self, scene, slots, sprites):
        self.group, self.settings = scene["homestead"], scene["fisherman"]
        self.size, self.slots, self.sprites = scene["size"], slots, sprites
        self.seed, self.called, self._drawn = 0, None, {}
        points = self._points_home()
        spot = self.settings["stargazing"]["x"], self.settings["stargazing"]["y"]
        leaves_path = int(np.argmin(np.hypot(*(points - spot).T)))
        self.ways = {
            ("dock", "home"): _measured(points),
            ("dock", "lawn"): _measured(np.vstack([points[:leaves_path + 1], spot])),
            ("lawn", "home"): _measured(np.vstack([spot, points[-6:]])),
            ("dock", "porch"): _measured(points[:-3]), ("lawn", "porch"): _measured(np.vstack([spot, points[-6:-3]])),
            ("porch", "home"): _measured(points[-4:])}
        self.sees = None
        self.place, self._last = None, None
        self.snow_on_hat = 0.0
        self.trip = None

    def call(self, seconds):
        last = self.called[1] if self.called else -1
        self.called = seconds, (last + 1) % len(ACTIONS)

    def paint(self, picture, seconds, season, rings):
        if self.place == "dock":
            self._fishing(picture, seconds, season, rings)
            return
        self._put(picture, "chair", self._empty_chair)
        if self.trip:
            self._walking(picture, season.clothes, *self.trip)
        elif self.place == "lawn":
            self._gazing(picture, seconds)
        elif self.place == "porch":
            right = self.sees is not None and self.sees > self.seen_at()[0]
            self._person(picture, season.clothes, *self.seen_at(), right, 1, False)

    def advance(self, seconds, hour, season, starry, rain, snow, ship, fireworks=None):
        self.sees, self.celebrates = ship if fireworks is None else fireworks, fireworks is not None
        goal, home = self._wants(hour, season, starry, rain), self.settings["home"]
        clock = season.day // 1 * 24 + hour
        passed, skipped = 0.0, True
        if self._last:
            passed = clamp(seconds - self._last[0])
            skipped = not -0.01 <= (clock - self._last[1]) * 3600 <= 3 * passed + 1
        self._last = seconds, clock
        self._catch_snow(passed * snow, self.place == "dock" and self._posture(seconds)[0] == "hat")
        if skipped:
            self.place, self.trip = goal, None
        if self.place and self.place != goal:
            way = (self.place, goal) if (self.place, goal) in self.ways else (goal, self.place)
            self.trip = way, (0.0 if way[0] == self.place else self.ways[way][1][-1]), 0
            self.place = None
        if self.trip:
            way, walked, direction = self.trip
            if goal in way:
                direction = 1 if goal == way[1] else -1
            walked += direction * passed * home["hurry_speed" if rain > 0.05 else "walk_speed"]
            self.trip = way, walked, direction
            if not 0 <= walked <= self.ways[way][1][-1]:
                self.place, self.trip = way[1 if walked > 0 else 0], None

    def _catch_snow(self, amount, touches_hat):
        self.snow_on_hat = min(self.snow_on_hat + amount / 150, 1)
        if touches_hat or self.place == "home":
            self.snow_on_hat = 0.0

    def _wants(self, hour, season, starry, rain):
        home, sky = self.settings["home"], self.settings["stargazing"]
        back, leaves = season.sun_hours[0] + home["after_sunrise"], season.sun_hours[1] + home["after_sunset"]
        if rain > (0.12 if self.place in ("dock", "lawn") else 0.03):
            return "home"
        if back <= hour < leaves:
            return "dock"
        outside = season.clothes == "summer" and starry and hash01(int(season.day), self.seed, 581) < sky["chance"]
        if outside and leaves <= hour < min(leaves + sky["hours"], 23.95):
            return "lawn"
        return "porch" if self.celebrates or self.sees is not None and leaves <= hour < 23.95 else "home"

    def seen_at(self):
        man, sky = self.group["person"], self.settings["stargazing"]
        if self.trip:
            return self._on_way(*self.trip[:2])
        if self.place == "dock":
            return self._on_screen(man["x"], man["y"] + 6)
        if self.place == "lawn":
            return sky["x"], sky["y"]
        return tuple(round(float(value)) for value in self.ways["dock", self.place or "home"][0][-1])

    def _on_way(self, way, walked):
        points, distance = self.ways[way]
        return tuple(round(float(np.interp(walked, distance, points[:, n]))) for n in (0, 1))

    def _gazing(self, picture, seconds):
        sky = self.settings["stargazing"]
        event = planned(sky["thought"], THOUGHT, self.seed, seconds, 9)
        age = seconds - self.called[0] if self.called and 0 <= seconds - self.called[0] < 9 else None
        if age is None:
            age = seconds - event[0] if event else -1
        stage = 0 if age < 0 else 1 if age < 0.8 else 2 if age < 1.6 else 3 if age < 8 else 1

        def draw():
            canvas = Canvas(*self.size, self.slots)
            canvas.line((sky["x"] - 4, sky["y"] + 3), (sky["x"] + 13, sky["y"] + 4), "wood:F")
            canvas.sprite(self.sprites, "gazing", sky["x"] - 4, sky["y"] - 6)
            if stage >= 1:
                canvas.dot(sky["x"] - 2, sky["y"] - 8, "mug:F")
            if stage >= 2:
                canvas.dot(sky["x"] - 3, sky["y"] - 10, "mug:F")
                canvas.dot(sky["x"] - 4, sky["y"] - 10, "mug:F")
            if stage >= 3:
                canvas.sprite(self.sprites, "thought", sky["x"] - 10, sky["y"] - 16)
            return canvas
        self._put(picture, ("gazing", stage), draw)

    def _fishing(self, picture, seconds, season, rings):
        arm, turn, up, steam = self._posture(seconds)
        bite = planned(self.settings["bite"], BITE, self.seed, seconds, BITE_SECONDS + RING_SECONDS)
        age = seconds - bite[0] if bite else -1
        sinks = 2 if 0.4 < age < 0.9 or 1.6 < age < 2.4 else int(math.sin(seconds * 0.9) > 0.2)
        if bite:
            x, y = self._on_screen(*self.group["rod"]["bobber"])
            rings(x, y + 1, age - 0.4)
        breath = math.sin(2 * math.pi * seconds / self.settings["breath_seconds"]) > 0.3
        look = season.clothes, arm, turn, up, breath, sinks
        self._put(picture, look, lambda: self._draw(*look))
        if self.snow_on_hat > 0.35 and season.clothes == "winter":
            much = self.snow_on_hat > 0.75
            man = self.group["person"]
            x, y = self._on_screen(man["x"] + 5 + turn, man["y"] - 2 - up)

            def snow():
                canvas = Canvas(*self.size, self.slots)
                canvas.sprite(self.sprites, "snow_on_hat_2" if much else "snow_on_hat_1", x - (2 if much else 1), y)
                return canvas
            self._put(picture, ("snow", much, x, y), snow)
        if steam:
            self._steam(picture, seconds)

    def _put(self, picture, key, draw):
        if key not in self._drawn:
            self._drawn[key] = draw().pixels()
        rows, cols, slots = self._drawn[key]
        picture[rows, cols] = slots

    def outline(self):
        return self._draw("autumn", "rest", 0, 0, False, 0).layer != EMPTY

    def _posture(self, seconds):
        start, number = None, 0
        if self.called and 0 <= seconds - self.called[0] < ACTION_SECONDS:
            start, number = self.called
        else:
            event = planned(self.settings["idle"], IDLE, self.seed, seconds, ACTION_SECONDS)
            if event:
                start, number = event[0], int(hash01(event[1], self.seed, 551) * len(ACTIONS))
        if self.sees is not None and not (self.called and start == self.called[0]):
            x = self.seen_at()[0]
            return "rest", (self.sees < x - 60) - (self.sees > x + 60), 1, False
        if start is None:
            return "rest", 0, 0, False
        name = list(ACTIONS)[number]
        current = ["rest", 0, 0]
        for second, *posture in ACTIONS[name]:
            if seconds - start >= second:
                current = posture
        return *current, name == "sip" and current[0] != "rest"

    def _canvas(self):
        canvas = Canvas(*self.size, self.slots)
        canvas.place(self.group["x"], self.group["y"], mirrored=self.group["facing"] == "left")
        return canvas

    def _on_screen(self, x, y):
        return self.group["x"] + (-x if self.group["facing"] == "left" else x), self.group["y"] + y

    def _draw(self, clothes, arm, turn, up, breath, sinks):
        canvas, man, rod = self._canvas(), self.group["person"], self.group["rod"]
        x, y = man["x"], man["y"]
        hand, tip, bobber = rod["hand"], rod["tip"], rod["bobber"]
        if arm == "stretch":
            tip = [tip[0] - 1, tip[1] - 3]
        canvas.line(hand, tip, "gear:F")
        for i in range(5):
            canvas.dot(hand[0] - 2 + i, hand[1] + 1 - round(i * 0.8), "wood_top:F")
        bottom = bobber[1] + sinks
        for row in range(tip[1] + 1, bottom):
            t = (row - tip[1]) / (bottom - tip[1])
            canvas.dot(round(tip[0] + (bobber[0] - tip[0]) * t ** 1.8), row, "line:F")
        for dx in (0, 1):
            if sinks < 2:
                canvas.dot(bobber[0] + dx, bottom, "bobber:0")
            if sinks == 0:
                canvas.dot(bobber[0] + dx, bottom + 1, "steel:T")
        canvas.sprite(self.sprites, "person_breath" if breath else "person_body", x, y + 5)
        for lifted in range(up + 1):
            canvas.sprite(self.sprites, "person_head", x + turn, y - lifted)
        if f"hat_{clothes}" in self.sprites:
            canvas.sprite(self.sprites, f"hat_{clothes}", x + turn, y - 2 - up)
        canvas.sprite(self.sprites, "chair", x + 1, y + 6)
        dx, dy = self.settings["arms"][arm]
        canvas.sprite(self.sprites, f"arm_{arm}", x + dx, y + dy)
        return canvas

    def _empty_chair(self):
        canvas, man = self._canvas(), self.group["person"]
        canvas.sprite(self.sprites, "chair", man["x"] + 1, man["y"] + 6)
        return canvas

    def _points_home(self):
        points = [(i + 3, -i / 2 + 2) for i in range(self.group["person"]["x"] - 4, 0, -2)]
        points += reversed(door_path(self.group["cabin"]))
        return np.array([self._on_screen(*point) for point in points], float)

    def _walking(self, picture, clothes, way, walked, direction):
        x, y = self._on_way(way, walked)
        right = self._on_way(way, walked + 4 * direction)[0] >= x
        step = int(walked / 3.5) % 2
        self._person(picture, clothes, x, y, right, step, way != ("porch", "home"))

    def _person(self, picture, *look):
        self._put(picture, ("person", look), lambda: self._draw_person(*look))

    def _draw_person(self, clothes, x, y, right, step, with_rod):
        canvas = Canvas(*self.size, self.slots)
        canvas.place(x, y, mirrored=not right)
        if with_rod:
            canvas.line((1, -6), (-9, -17), "wood:F")
        canvas.sprite(self.sprites, f"walk_legs_{step + 1}", -3, -2)
        canvas.sprite(self.sprites, "walk_body", -3, -7 + step)
        canvas.sprite(self.sprites, "walk_head", -3, -12 + step)
        if f"hat_{clothes}" in self.sprites:
            canvas.sprite(self.sprites, f"hat_{clothes}", -5, -15 + step)
        return canvas

    def _steam(self, picture, seconds):
        man = self.group["person"]
        for n in range(3):
            age = (seconds * 0.55 + n / 3) % 1
            x, y = self._on_screen(man["x"] - 1, man["y"] + 1)
            x, y = round(x + 1.3 * math.sin(age * 5 + n)), round(y - 7 * age)
            picture[y, x] = self.slots["smoke:T" if age < 0.6 else "smoke:F"]


def _measured(points):
    return points, np.concatenate([[0], np.cumsum(np.hypot(*np.diff(points, axis=0).T))])


class Smoke:
    LASTS, EVERY, REACH = 12.0, 0.5, 4

    def __init__(self, settings, slots, chimney):
        self.settings, self.slots, self.chimney = settings, slots, chimney
        around = np.arange(-self.REACH, self.REACH + 1)
        self.dy, self.dx = np.meshgrid(around, around, indexing="ij")

    def paint(self, picture, seconds, season, is_day, progress, wind, rain):
        warm = is_day and progress < 0.85
        strength = season.mix(self.settings["day" if warm else "evening"])
        strength = max(strength, 0.7 * rain)
        if not strength:
            return
        n = np.arange(int(seconds / self.EVERY), int((seconds - self.LASTS) / self.EVERY), -1)[:, None, None]
        age = (seconds - n * self.EVERY) / self.LASTS
        luck = hash01(n, 2, 570)
        x = (self.chimney[0] + (10 + 34 * wind) * age ** (1.4 - 0.3 * wind)
             + 3 * age * np.sin(seconds * 0.35 + 2 * luck + n * 0.15))
        y = self.chimney[1] - (36 - 14 * wind) * age ** 0.9
        inside = np.hypot(self.dx, self.dy * 1.2) <= 0.7 + 2.8 * age + luck
        speck = hash01(self.dx + 9 * self.dy + 40, n, 571) < strength ** 0.5 * (0.95 - 0.95 * age)
        shown = inside & speck
        rows = (np.round(y).astype(int) + self.dy)[shown]
        cols = (np.round(x).astype(int) + self.dx)[shown]
        light = np.broadcast_to((self.dy <= 0) & (age < 0.55), shown.shape)[shown]
        picture[rows, cols] = np.where(light, self.slots["smoke:T"], self.slots["smoke:F"])
