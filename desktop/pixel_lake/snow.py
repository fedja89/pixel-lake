import copy

import numpy as np

from .noise import fractal, hash01


class SnowMap:
    def __init__(self, width, height, patch=11):
        self.needed = np.full((height, width), 2.0)
        self.mountain = np.zeros((height, width), int)
        yy, xx = np.mgrid[0:height, 0:width]
        patches = np.clip(0.5 + fractal(xx / patch, yy / patch * 2.2, 190, 3), 0, 1)
        self.uneven = 0.28 * patches + 0.12 * hash01(xx, yy, 191)

    def on_mountain(self, number, where, snowline_needed):
        self.needed[where], self.mountain[where] = snowline_needed[where], number

    def in_valley(self, where, heights):
        needed = 0.04 + 0.55 * (1 - np.clip(heights / 90, 0, 1)) + self.uneven
        self.needed[where], self.mountain[where] = needed[where], 0

    def with_valley(self, where, heights):
        result = copy.copy(self)
        result.needed, result.mountain = self.needed.copy(), self.mountain.copy()
        result.in_valley(where, heights)
        return result

    def cover(self, layer, slots, valley, snowlines):
        today = np.array([valley, *snowlines])[self.mountain]
        variant = np.maximum(layer, 0) // slots.count * slots.count
        return np.where(self.needed < today, slots.snowy[layer - variant] + variant, layer)
