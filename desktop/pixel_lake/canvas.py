import math

import numpy as np

from .tools import inside

EMPTY = -1
BAYER = np.array([[0, 8, 2, 10], [12, 4, 14, 6], [3, 11, 1, 9], [15, 7, 13, 5]]) / 16


class Canvas:
    def __init__(self, width, height, slots):
        self.width, self.height, self.slots = width, height, slots
        self.layer = np.full((height, width), EMPTY, np.int32)
        self.origin, self.mirrored = (0, 0), False

    def place(self, x, y, mirrored):
        self.origin, self.mirrored = (x, y), mirrored

    def on_screen(self, x, y):
        return self.origin[0] + (-x if self.mirrored else x), self.origin[1] + y

    def dot(self, x, y, slot):
        x, y = self.on_screen(x, y)
        if self.mirrored and isinstance(slot, str):
            slot = slot[:-1] + {"L": "R", "R": "L"}.get(slot[-1], slot[-1])
        if inside(self.layer.shape, y, x):
            self.layer[y, x] = self.slots[slot] if isinstance(slot, str) else slot

    def line(self, start, end, slot):
        steps = max(abs(end[0] - start[0]), abs(end[1] - start[1]), 1)
        for i in range(steps + 1):
            self.dot(round(start[0] + (end[0] - start[0]) * i / steps),
                     round(start[1] + (end[1] - start[1]) * i / steps), slot)

    def polygon(self, points, slot):
        ys = [p[1] for p in points]
        for y in range(math.floor(min(ys)), math.ceil(max(ys)) + 1):
            crossings = []
            for (x0, y0), (x1, y1) in zip(points, points[1:] + points[:1]):
                if min(y0, y1) <= y <= max(y0, y1):
                    crossings += [x0, x1] if y0 == y1 else [x0 + (x1 - x0) * (y - y0) / (y1 - y0)]
            if crossings:
                for x in range(round(min(crossings)), round(max(crossings)) + 1):
                    self.dot(x, y, slot(x, y) if callable(slot) else slot)

    def sprite(self, sprites, name, x, y):
        for row, text in enumerate(sprites[name]):
            for column, letter in enumerate(text):
                if letter != ".":
                    self.dot(x + column, y + row, sprites["keys"][letter])

    def pixels(self):
        rows, cols = np.nonzero(self.layer != EMPTY)
        return rows, cols, self.layer[rows, cols]


class Landscape(Canvas):
    def __init__(self, width, height, slots):
        super().__init__(width, height, slots)
        self.depth = np.full((height, width), -1, np.int32)
        self.thickness = np.full((height, width), 2, np.int32)
        self.ground = np.zeros((height, width), np.int32)
        self.ground_z = np.full((height, width), -1, np.int32)
        self.owner = np.full((height, width), -1, np.int32)

    def shadow_behind(self, picture, x, y):
        height, width = picture.shape
        shape = np.zeros((height + 2, width + 2), bool)
        for dy in (0, 1):
            for dx in (0, 1, 2):
                shape[dy:dy + height, dx:dx + width] |= picture != EMPTY
        x, y = x - 1, y - 1
        left, top = max(0, -x), max(0, -y)
        right, bottom = min(width + 2, self.width - x), min(height + 2, self.height - y)
        if left < right and top < bottom:
            part = shape[top:bottom, left:right]
            target = self.layer[y + top:y + bottom, x + left:x + right]
            target[part] = self.slots.darker[target[part]]
            ground = self.ground[y + top:y + bottom, x + left:x + right]
            ground[part & (ground > 0)] += 1

    def stamp(self, picture, x, y, z, owner):
        height, width = picture.shape
        left, top = max(0, -x), max(0, -y)
        right, bottom = min(width, self.width - x), min(height, self.height - y)
        if left < right and top < bottom:
            part = picture[top:bottom, left:right]
            target = self.layer[y + top:y + bottom, x + left:x + right]
            target[part != EMPTY] = part[part != EMPTY]
            for values, new in ((self.depth, z), (self.ground, 0), (self.owner, owner)):
                values[y + top:y + bottom, x + left:x + right][part != EMPTY] = new
