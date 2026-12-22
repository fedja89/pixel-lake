import math

import numpy as np

from .canvas import EMPTY
from .noise import hash01

PLAN = 800


class Battleship:
    def __init__(self, scene, slots):
        self.settings, self.slots = scene["battleship"], slots
        self.width, self.height = scene["size"]
        self.city, self.seed = scene["elevator"]["x"], 0
        self.shines_through = np.zeros(1 + len(slots.sky_objects), int)
        for name, family in slots.sky_family.items():
            if name.startswith("ring_"):
                self.shines_through[family] = int(name[5:]) // 5
        self.glow = slots.sky_family["engine_1"]
        self.glow_shades = slots.shades("engine")
        hull = self._draw()
        self.length = hull.shape[1]
        self.looks = {1: hull, -1: hull[:, ::-1]}
        self._prepare_exhaust(hull)
        self._last_exhaust = None, None
        self.started, self._last = None, None

    def call(self, seconds):
        if not self.position(seconds):
            self._start(seconds - 6)

    def _start(self, seconds):
        from_left = hash01(int(seconds * 10), self.seed, PLAN) < self.settings["from_left"]
        self.started = seconds, 1 if from_left else -1

    def advance(self, seconds, day, hour, season, clear):
        first, last = self.settings["after_sunset"]
        clock, before = day * 24 + hour, self._last
        self._last = seconds, clock
        if self.started and not 0 <= seconds - self.started[0] < self.settings["seconds"]:
            self.started = None
        if not before or self.started or not clear or hash01(day, self.seed, PLAN + 1) > self.settings["chance"]:
            return
        sunset = season.sun_hours[1]
        first, last = sunset + first, min(sunset + last, 23.9)
        moment = day * 24 + first + (last - first) * float(hash01(day, self.seed, PLAN + 2))
        if before[1] < moment <= clock and (clock - before[1]) * 3600 < 3 * (seconds - before[0]) + 1:
            self._start(seconds)

    def position(self, seconds):
        if not self.started:
            return None
        way, heading = (seconds - self.started[0]) / self.settings["seconds"], self.started[1]
        if not 0 <= way < 1:
            return None
        total = self.width + self.length
        left = -self.length + total * way if heading > 0 else self.width - total * way
        rise = self.settings["rise"] * math.sin(math.pi * way)
        return round(left), round(self.settings["y"] - rise) - self.looks[1].shape[0] // 2, heading

    def middle(self, seconds):
        place = self.position(seconds)
        return place and place[0] + self.length // 2

    def greeting(self, seconds):
        x = self.middle(seconds)
        return 0.0 if x is None else math.exp(-((x - self.city) / 130) ** 2)

    def paint(self, picture, seconds):
        place = self.position(seconds)
        if not place:
            return
        left, top, heading = place
        x0, x1 = max(left, 0), min(left + self.length, self.width)
        hull, glow = (look[:, x0 - left:x1 - left] for look in (self.looks[heading], self._exhaust(seconds, heading)))
        rows = slice(top, top + len(hull))
        picture[rows, x0:x1] = self._in_the_sky(picture[rows, x0:x1], hull, glow)

    def reflect(self, mirrored, lake, seconds):
        place = self.position(seconds)
        if not place:
            return mirrored
        left, top, heading = place
        hull, glow = self.looks[heading], self._exhaust(seconds, heading)
        rows, cols = lake.sky_rows - top, lake.cols - left
        hit = lake.shows_sky & (rows >= 0) & (rows < len(hull)) & (cols >= 0) & (cols < self.length)
        cells, rows, cols = (lake.rows * self.width + lake.cols)[hit], rows[hit], cols[hit]
        mirrored = mirrored.copy()
        mirrored[cells] = self._in_the_sky(mirrored[cells], hull[rows, cols], glow[rows, cols])
        return mirrored

    def _in_the_sky(self, behind, hull, glow):
        bands = self.slots.bands
        family = np.minimum(behind // bands, len(self.shines_through) - 1)
        sky = self.slots.open_sky(behind)
        light = sky & (hull == EMPTY) & (glow > self.shines_through[family])
        result = np.where(sky & (hull != EMPTY), hull, behind)
        return np.where(light, (self.glow + glow - 1) * bands + behind % bands, result)

    def _draw(self):
        s = self.settings
        tail, length, tall = s["tail"], s["length"], 2 * s["half_height"]
        wide, middle = tail + length, s["half_height"]
        yy, xx = np.mgrid[0:tall, 0:wide]
        x, y = xx - tail, yy - middle
        top, bottom = (np.interp(x, *zip(*s[name]), left=0, right=0) for name in ("top", "bottom"))
        hull = np.full((tall, wide), EMPTY)

        def put(mask, name):
            hull[mask] = self.slots[name]

        def ring(near):
            a, b = s["ring"]["radius"]
            across = x - s["ring"]["x"] + 0.16 * y
            half = (across < 0) == near
            for part, side in ((0, "S"), (1, "F"), (2, "T")):
                off = np.hypot(across / (a + part), y / (b + part))
                put(half & (np.abs(off - 1) < 0.6 / a), f"ship:{side if near else 'S'}")
            angle = np.arctan2(y / b, across / a)
            lamp = np.abs(np.hypot(across / (a + 1), y / (b + 1)) - 1) < 0.5 / a
            spots = (np.floor(angle * 9) % 3 == 0) & lamp & half
            for step in range(8):
                put(spots & (np.floor((angle + math.pi) / (2 * math.pi) * 8) % 8 == step), f"ship_line:{step}")

        ring(False)
        for at, half, high in s["towers"]:
            slim = half * (1 - np.clip(np.abs(y) / abs(high), 0, 1) ** 1.6)
            inside = (np.abs(x - at) <= slim) & (y * -np.sign(high) >= 0) & (np.abs(y) <= abs(high))
            put(inside, "ship:F")
            put(inside & (x > at + slim - 1), "ship:T" if high > 0 else "ship:S")
            put(inside & (x < at - slim * 0.3), "ship:S")
            lit = inside & (np.abs(x - at) < slim - 0.5) & (y % 3 == 0) & (hash01(x, y, PLAN + 3) > 0.45)
            for step in range(8):
                put(lit & (x * 8 // length % 8 == step), f"ship_window:{step}")

        body = (x >= 0) & (x < length) & (y >= top) & (y <= bottom)
        depth = (y - top) / np.maximum(bottom - top, 1)
        plates = hash01(x // 11 + (y // 3) * 5, y // 3, PLAN + 4)
        put(body, "ship:F")
        put(body & (depth > 0.5 + 0.18 * (plates - 0.5)), "ship:S")
        put(body & (depth > 0.84), "ship:D")
        put(body & (plates > 0.8) & (depth < 0.5), "ship:L")
        put(body & (x % 11 == 0) & (plates > 0.35) & (depth > 0.15) & (depth < 0.8), "ship:S")
        put(body & (y < top + 1), "ship:T")
        beak = (x > s["beak"]) & (np.abs(y - 0.5) < 1.2 * np.clip((x - s["beak"]) / 18, 0, 1))
        hull[beak] = EMPTY
        rows = np.isin(y, s["window_rows"]) & body & (y > top + 1.5) & (y < bottom - 1.5) & (x % 2 == 0)
        rows &= hash01(x // 2, y, PLAN + 5) > 0.35 + 0.3 * (hash01(x // 16, y, PLAN + 6) > 0.6)
        line = body & (y == 0) & (x > 6) & (x < s["beak"]) & (x % 7 != 0)
        for step in range(8):
            part = x * 8 // length == step
            put(rows & part, f"ship_window:{step}")
            put(line & part, f"ship_line:{step}")
        put((x >= s["beak"] - 1) & (x <= s["beak"] + 3) & (np.abs(y - 0.5) < 1), "ship_engine:0")
        ring(True)

        for at, size in s["engines"]:
            put((x >= -2) & (x < 2) & (np.abs(y - at) <= size), "ship_engine:0")
        return hull

    def _prepare_exhaust(self, hull):
        tail, middle = self.settings["tail"], self.settings["half_height"]
        yy, xx = np.mgrid[0:len(hull), 0:tail + 8]
        self.x, self.y = xx - tail, yy - middle
        self.away = np.clip(-self.x / tail, 0, 1)
        self.heat = sum(np.exp(-(np.hypot(self.x, (self.y - at) * 1.3) / (size * 2.6)) ** 2)
                        for at, size in self.settings["engines"])

    def _exhaust(self, seconds, heading):
        if self._last_exhaust[0] != (seconds, heading):
            self._last_exhaust = (seconds, heading), self._glow_at(seconds, heading)
        return self._last_exhaust[1]

    def _glow_at(self, seconds, heading):
        s, x, y, away = self.settings["exhaust"], self.x, self.y, self.away
        flown = seconds * s["speed"]
        strength = np.zeros(x.shape)
        for n, (at, size) in enumerate(self.settings["engines"]):
            puffs = 0.72 + 0.28 * np.sin(2 * math.pi * (x + flown) / s["puff"] + 2.2 * n)
            drift = 2.4 * away * np.sin((x + 0.7 * flown) / 8 + 3 * n)
            jet = np.exp(-((y - at - drift) / (size * (0.75 + 1.5 * away))) ** 2)
            tongue = 7 + 3 * math.sin(seconds * 2.1 + 2 * n)
            flame = np.exp(-((y - at) / (0.55 * size)) ** 2) * np.clip(1 + x / tongue, 0, 1)
            strength = np.maximum(strength, np.maximum((1 - away) ** 1.3 * jet * puffs, 1.3 * flame) * (x < 0))
        breath = 0.9 + 0.1 * math.sin(seconds * 1.3)
        grain = hash01(x + int(flown), y, PLAN + 7) - 0.5
        level = np.maximum(0.8 * strength, self.heat * breath) * self.glow_shades + 0.9 * grain
        spark = np.arange(s["sparks"])
        luck = hash01(spark, 0, PLAN + 8)
        flights, age = np.divmod(seconds * (0.22 + 0.12 * luck) + luck * 9, 1)
        side = hash01(spark, flights.astype(int), PLAN + 9) - 0.5
        tail = self.settings["tail"]
        rows = np.round(self.settings["half_height"] + side * (8 + 16 * age)).astype(int)
        level[rows, np.round((tail - 3) * (1 - age)).astype(int)] = np.maximum(self.glow_shades * (1.1 - age), 2)
        glow = np.zeros((len(x), self.length), int)
        glow[:, :x.shape[1]] = np.clip(np.round(level), 0, self.glow_shades)
        return glow if heading > 0 else glow[:, ::-1]
