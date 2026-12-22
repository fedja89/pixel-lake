import numpy as np

from .canvas import BAYER
from .noise import fractal, hash01, smooth_noise
from .sky import EXTRA
from .tools import clamp

MARGIN = 120
SPILL = 40
TONES = 4
REPEAT = 1400


class Clouds:
    def __init__(self, settings, scene, slots):
        self.settings, self.streaks = settings["sky"], scene["clouds"]
        self.highest = 3 - scene["view_up"]
        self.width, self.height = scene["size"][0], scene["horizon"] + EXTRA
        self.first, self.bands = slots.sky_family["cloud_1"], slots.bands
        self.streak_items = [slots.sky_family[f"cloud_{shade}"] * slots.bands for shade in ("light", "shade")]
        self._shapes = {}
        many = settings["sky"]["number"]
        n = np.arange(many)
        closeness = (n + 0.5) / many
        luck = hash01(n * 7 % many, 0, 612) * 0.72 + 0.10
        start = hash01(n, 1, 613) * (self.width + 2 * MARGIN)
        y = 101 - 88 * closeness ** 1.2 - 26 * closeness * hash01(n, 2, 613)
        self.heaps = list(zip(n.tolist(), closeness.tolist(), luck.tolist(), start.tolist(), y.tolist()))
        yy, xx = np.mgrid[0:self.height, 0:self.width]
        self.dither = BAYER[yy % 4, xx % 4]
        bent = xx + 30 * fractal(xx / 60, yy / 30, 614, 2)
        self.rolls = fractal(bent / 75, yy / 12, 610, 4) - 0.35 * fractal(xx / 40, yy / 6, 615, 2)
        self.cover = 0.5 + 0.55 * fractal(xx / 130, yy / 40, 611, 3)

    def look(self, drift, amount, overcast):
        items = np.zeros((self.height, self.width), int)
        for number, streak in enumerate(self.streaks):
            self._put(items, self._streak(number, streak), streak["x"] + 0.18 * drift, streak["y"], streak["length"])
        for n, closeness, luck, start, y in self.heaps:
            size = round(clamp((amount - luck) / 0.22) * 8)
            if size:
                self._heap(items, n, closeness, start + drift * (0.25 + 0.75 * closeness), y, size)
        if overcast:
            closed = self.cover < overcast * 1.1
            tone = np.clip(np.floor(0.65 + 3.6 * self.rolls + 0.8 * self.dither), 0, 2).astype(int)
            items[closed] = ((self.first + tone) * self.bands)[closed]
        return items

    def _heap(self, items, n, closeness, x, y, size):
        turn, x = divmod(x, self.width + 2 * MARGIN)
        key = n, int(turn) % 50, size
        if key not in self._shapes:
            if len(self._shapes) > 200:
                self._shapes.clear()
            self._shapes[key] = self._paint_heap(n * 50 + key[1], closeness, size / 8)
        shape = self._shapes[key]
        blank = int((shape > 0).any(axis=1).argmax())
        top = max(round(y) - shape.shape[0], self.highest - blank)
        self._stamp(items, shape, round(x) - MARGIN - shape.shape[1] // 2, top + EXTRA)

    def _paint_heap(self, seed, closeness, size):
        wide = (26 + 88 * closeness) * (0.7 + 0.6 * float(hash01(seed, 3, 613)))
        tall = (6 + 21 * closeness) * (0.7 + 0.6 * float(hash01(seed, 4, 613)))
        width, height = int(wide) + 8, int(tall * 1.8) + 4
        yy, xx = np.mgrid[0:height, -SPILL:width + SPILL].astype(float)
        up, light, inside = height - 1 - yy, np.full(xx.shape, -1.0), np.zeros(xx.shape, bool)
        edge = 0.26 * fractal(xx / 5, yy / 4, 620 + seed % 97, 3)
        for i in range(9):
            place = (i + 0.5) / 9 * 2 - 1 + 0.16 * (float(hash01(seed, 10 + i, 613)) - 0.5)
            grown = clamp((size - 0.10 - 0.45 * abs(place)) / 0.35)
            if grown < 0.45:
                continue
            top = tall * (1 - place ** 2) ** 0.7 * (0.55 + 0.75 * float(hash01(seed, 30 + i, 613))) * grown
            radius = max(top * 0.62, 2.0) * (0.35 + 0.65 * size)
            cx, cy = width / 2 + place * wide * 0.42, max(top - radius, radius * 0.25)
            dx, dy = (xx - cx) / (radius * 1.5), (up - cy) / radius
            part = np.hypot(dx, dy) < 1 + edge
            inside |= part
            light = np.where(part, np.maximum(light, dy * 0.75 + 0.25 * up / tall), light)
        inside &= up > 1.5 * edge
        tone = np.floor((light + 0.55) * 2.6 + 0.9 * edge + BAYER[yy.astype(int) % 4, xx.astype(int) % 4] * 0.9)
        return np.where(inside, (self.first + np.clip(tone, 0, TONES - 1).astype(int)) * self.bands, 0)

    def _streak(self, number, streak):
        key = "streak", number
        if key not in self._shapes:
            tall = 3 * streak["height"]
            yy, xx = np.mgrid[-tall:tall, 0:streak["length"]]
            ragged = fractal(xx / 21, yy / 3, 60 + number, 4)
            thickness = streak["height"] * (1 - (2 * xx / streak["length"] - 1) ** 2) * (0.55 + 0.9 * ragged)
            body = (yy > -thickness) & (yy < thickness * 0.45)
            self._shapes[key] = np.where(body, np.where(yy < -thickness * 0.15, *self.streak_items), 0)
        return self._shapes[key]

    def _put(self, items, shape, x, y, length):
        x = (x + MARGIN) % (self.width + 2 * MARGIN) - MARGIN
        self._stamp(items, shape, round(x - length / 2), round(y) + EXTRA - shape.shape[0] // 2)

    @staticmethod
    def _stamp(items, shape, left, top):
        height, width = shape.shape
        x0, y0 = max(0, -left), max(0, -top)
        x1, y1 = min(width, items.shape[1] - left), min(height, items.shape[0] - top)
        if x0 < x1 and y0 < y1:
            part = shape[y0:y1, x0:x1]
            target = items[top + y0:top + y1, left + x0:left + x1]
            target[part > 0] = part[part > 0]


class CloudShadows:
    def __init__(self, settings, depth, height, width):
        yy, self.columns = np.mgrid[0:height, 0:width]
        self.soft = (0.05 * (BAYER[yy % 4, self.columns % 4] - 0.5)).astype(np.float32)
        across, deep = settings["sky"]["shadow_size"]
        self.share = settings["sky"]["shadow_share"]
        zz, xx = np.mgrid[0:depth, 0:REPEAT].astype(float)
        pattern = fractal(xx / across, zz / deep, 630, 3)
        blend = np.clip((xx - REPEAT + 200) / 200, 0, 1)
        self.pattern = pattern * (1 - blend) + fractal((xx - REPEAT) / across, zz / deep, 630, 3) * blend
        self.levels = np.quantile(self.pattern, np.linspace(0, 1, 101))
        self.pattern = np.hstack([self.pattern, self.pattern]).astype(np.float32)

    def cast(self, rows, drift, amount, overcast):
        share = clamp((amount - 0.12) * 1.5) * self.share
        share += (1 - share) * overcast
        if share >= 0.995:
            return rows >= 0
        limit = np.interp(1 - share, np.linspace(0, 1, 101), self.levels)
        along = self.columns + (-int(drift)) % REPEAT
        return (self.pattern[rows, along] + self.soft > np.float32(limit)) & (rows >= 0)


class Swaying:
    def __init__(self, settings, trees, owner, depth, objects_free, ground_rows):
        self.settings, self.width = settings["trees"], owner.shape[1]
        sizes = np.array([tree[3] for tree in trees] + [0])
        moves = (owner >= 0) & (sizes[owner] >= self.settings["smallest"]) & objects_free
        rows, cols = np.nonzero(moves)
        mine = owner[rows, cols]
        self.tree = rows * self.width + cols
        size = sizes[mine]
        up = np.clip((ground_rows[mine] - rows) / size, 0, 1)
        self.reach = up ** 1.4 * np.clip(size / 45, 0.3, 1.1) * self.settings["bend"]
        numbers, self.mine = np.unique(mine, return_inverse=True)
        self.x = np.array([tree[2] for tree in trees])[numbers]
        self.z = np.array([tree[0] for tree in trees])[numbers]
        self.beat = 2 * np.pi * hash01(numbers, 3, 640)
        near = moves.copy()
        for step in (-2, -1, 1, 2):
            near[:, max(step, 0):self.width + min(step, 0)] |= moves[:, max(-step, 0):self.width + min(-step, 0)]
        near &= objects_free
        near[:, :2] = near[:, -2:] = False
        self.near = np.nonzero(near.ravel())[0]
        depth, self.beside = depth.ravel(), []
        for step in (-2, -1, 1, 2):
            possible = np.nonzero(depth[self.near - step] >= depth[self.near])[0]
            self.beside.append((step, possible, self.near[possible] - step))
        self.shift = np.zeros(owner.size, np.int8)

    def sources(self, wind, gusts, seconds):
        gust = 0.5 + 0.9 * smooth_noise((self.x - gusts) / self.settings["gust"][0], self.z / 60, 641)
        swing = np.sin(seconds * (1.1 + 0.9 * wind) + self.beat - self.x / 40)
        bend = wind * (0.55 * gust + 0.50 * swing * np.clip(gust + 0.25, 0.25, 1))
        self.shift[self.tree] = np.clip(np.rint(self.reach * bend[self.mine]), -2, 2)
        source = self.near - self.shift[self.near]
        for step, possible, beside in self.beside:
            covers = self.shift[beside] == step
            source[possible[covers]] = beside[covers]
        moved = source != self.near
        return self.near[moved], source[moved]
