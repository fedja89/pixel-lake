import numpy as np

from .noise import hash01, smooth_noise
from .tools import smoothstep

REACH = 40


class Course:
    def __init__(self, points, shape):
        points = np.array(points, float)
        length = np.sqrt((np.diff(points[:, :3], axis=0) ** 2).sum(axis=1))
        reached = np.concatenate([[0], np.cumsum(length)])
        at = np.arange(0, reached[-1], 0.2)
        xs, zs, heights, widths = (np.interp(at, reached, points[:, n]) for n in range(4))
        self.path = np.stack([xs, zs], axis=1)
        sideways = np.hypot(np.gradient(xs), np.gradient(zs))
        drops = -np.gradient(heights) / np.maximum(sideways, 1e-3)

        zz, xx = np.mgrid[0:shape[0], 0:shape[1]]
        self.distance, nearest = np.full(shape, np.inf), np.zeros(shape, int)
        for n, (x, z) in enumerate(zip(xs, zs)):
            near = tuple(slice(max(int(at) - REACH, 0), max(int(at) + REACH, 0)) for at in (z, x))
            distance = np.hypot(xx[near] - x, zz[near] - z)
            closer = distance < self.distance[near]
            self.distance[near][closer], nearest[near][closer] = distance[closer], n
        self.along, self.level = at[nearest], heights[nearest]
        self.half_width, self.steep = widths[nearest], drops[nearest]

    def carve(self, heights, banks):
        near = np.clip(1 - (self.distance - self.half_width - 1) / banks, 0, 1)
        heights += (self.level - heights) * smoothstep(near)


class River:
    def __init__(self, river, slots, land, is_river, depth):
        rows, cols = np.nonzero(is_river)
        z, course = depth[rows, cols], land.course
        self.settings, self.slots, self.rows, self.cols = river, slots, rows, cols
        self.falling = course.steep[z, cols] > 1
        self.along = course.along[z, cols] + rows - land.rows[z, cols]
        self.across = np.where(self.falling, cols, rows) / 1.3
        before = np.zeros(is_river.shape, bool)
        before[rows, cols] = self.falling
        above = [before[np.maximum(rows - up, 0), np.maximum(cols - left, 0)] for up in (1, 2, 3) for left in (0, 2)]
        self.white = np.where(self.falling, 0.5, np.where(np.any(above, axis=0), 0.75, -0.5))
        self.grain = 0.3 * (hash01(cols // 2, rows, 180) - 0.5)
        names = ["river:S", "river:F", "foam:S", "foam:F", "foam:T"]
        self.tones = np.array([[slots.further[n][slots[name]] for name in names] for n in range(4)])
        self.level = land.distance_level(z, 0)

    def paint(self, picture, still, seconds):
        s = self.settings
        speed = np.where(self.falling, s["fall_speed"], s["stream_speed"])
        stretch = np.where(self.falling, 6.0, 7.0)
        light = smooth_noise(self.across, (self.along - seconds * speed) / stretch, 181)
        tone = np.digitize(light + self.white + self.grain, (-0.75, 0.0, 0.4, 0.85))
        shade = np.where(tone < 2, still[self.rows, self.cols] // self.slots.count * self.slots.count, 0)
        picture[self.rows, self.cols] = self.tones[self.level, tone] + shade
