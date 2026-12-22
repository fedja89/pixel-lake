import numpy as np

from .events import planned
from .noise import hash01
from .tools import inside

KINDS = ("beech", "oak", "birch", "beech")
FALL_SPEED, FALL_HEIGHT = 5.0, 30


class Leaves:
    def __init__(self, settings, slots, visible, mouth, ground_top):
        self.settings, self.visible, self.width = settings, visible, visible.shape[1]
        self.mouth = mouth[0], mouth[1] + ground_top
        self.colors = np.array([[slots[f"{kind}_early:{side}"] for side in "TF"] for kind in KINDS])
        rows, cols = np.nonzero(visible)
        self.water = np.stack([cols, rows], axis=1)
        below = np.zeros(visible.shape, bool)
        below[:-5] = ~visible[5:]
        middle = np.median(rows)
        self.edge = self.water[below[rows, cols] & (rows > middle)]

    def paint(self, picture, seconds, seed, amount):
        if amount > 0 and len(self.edge):
            self._drifting(picture, seconds, seed, amount)
            self._gathered(picture, seconds, seed, amount)
            self._falling(picture, seconds, seed, amount)

    def _drifting(self, picture, seconds, seed, amount):
        leaf = np.arange(round(self.settings["drifting"] * amount))
        pair = leaf - (leaf % 4 == 3)
        lasts = 260 + 240 * hash01(pair, seed, 501)
        clock = seconds / lasts + hash01(pair, seed, 502)
        trip, age = np.floor(clock).astype(int), (clock % 1) * lasts
        start = self.water[(hash01(pair, trip + seed, 503) * len(self.water)).astype(int)].astype(float)
        by_river = hash01(pair, trip + seed, 504) < 0.3
        start[by_river] = self.mouth
        near = self._near(start[:, 1])
        lean = hash01(pair, trip + seed, 505)
        x = start[:, 0] + age * (0.12 + 0.30 * lean) * (0.5 + near) + 5 * near * np.sin(age / 19 + 6 * lean)
        y = start[:, 1] + age * (0.03 + 0.09 * lean) * (0.5 + near) + 1.5 * np.sin(age / 13 + 9 * lean)
        self._draw(picture, x + 2 * (leaf != pair), y + (leaf != pair), leaf + trip)

    def _gathered(self, picture, seconds, seed, amount):
        leaf = np.arange(round(self.settings["gathered"] * amount))
        heap = hash01(leaf // 4, seed, 511)
        spots = self.edge[(heap * len(self.edge)).astype(int)]
        x = spots[:, 0] + 18 * (hash01(leaf, seed, 512) - 0.5) + 0.8 * np.sin(seconds / 7 + leaf)
        y = spots[:, 1] - 10 * hash01(leaf, seed, 513) ** 1.5 + 0.6 * np.sin(seconds / 5 + leaf * 2)
        self._draw(picture, x, y, leaf)

    def _falling(self, picture, seconds, seed, amount):
        falling = self.settings["falling"]
        event = planned({**falling, "chance": falling["chance"] * amount}, 520, seed, seconds, falling["lasts"])
        if event:
            age, number = seconds - event[0], event[1]
            x, y = self.edge[int(hash01(number, seed, 521) * len(self.edge))]
            left = FALL_HEIGHT - age * FALL_SPEED
            if left > 0:
                swing = np.sin(age * 2.1)
                place = round(x - 0.35 * left + 3 * swing), round(y - left + abs(swing))
                if 0 <= place[0] < self.width - 1:
                    tone = self.colors[number % len(KINDS)]
                    picture[place[1], place[0]] = tone[0]
                    picture[place[1], place[0] + 1] = tone[int(swing < 0)]
            else:
                floating = age - FALL_HEIGHT / FALL_SPEED
                self._draw(picture, *np.array([[x + 0.15 * floating], [y - 0.04 * floating]]), np.array([number]))

    def _near(self, y):
        return np.clip((y - 150) / 170, 0, 1)

    def _draw(self, picture, x, y, look):
        x, y = np.round(x).astype(int), np.round(y).astype(int)
        colors = self.colors[look % len(KINDS)]
        close = self._near(y) > 0.45
        for dx, tone in ((0, colors[:, 0]), (1, colors[:, 1])):
            ok = inside(picture.shape, y, x + dx) & (close | (dx == 0))
            ok[ok] = self.visible[y[ok], x[ok] + dx]
            picture[y[ok], x[ok] + dx] = tone[ok]
