import math
from types import SimpleNamespace

import numpy as np

from .canvas import EMPTY
from .lighting import SIDES
from .noise import fractal, hash01, smooth_noise
from .river import Course
from .tools import clamp, inside
from .trees import drops_leaves, tree as tree_picture


def curve(points, at):
    px, py = zip(*points)
    return np.interp(at, px, py)


def paint_mountain(canvas, mountain, number, snow, bottom):
    xs = np.arange(canvas.width)
    yy, xx = np.mgrid[0:canvas.height, 0:canvas.width]
    seed = mountain["seed"]
    ridge = (curve(mountain["points"], xs)
             - mountain["rough"] * 1.6 * fractal(xs / mountain["scale"], 0.5, seed, 4))
    depth = yy - ridge[None, :]
    inside = (depth >= 0) & (yy < bottom)
    bend = 11 * fractal(xx / 27, yy / 19, seed + 5, 3) * np.clip(depth / 16, 0, 1.5)
    column = np.clip(xx + bend, 4, canvas.width - 5).astype(int)
    slope = (ridge[column + 4] - ridge[column - 4]) / 8
    relief = (fractal((xx + 2) / 12, yy / 15, seed + 9, 4) - fractal((xx - 2) / 12, yy / 15, seed + 9, 4))
    face = slope + relief * 1.5
    side = np.where(face > 0.10, "R", np.where(face < -0.10, "L", "F"))
    side = np.where(fractal(xx / 10, yy / 14, seed + 14, 4) < -0.30, "S", side)
    ragged = np.maximum(1 + 0.9 * fractal(xx / 9, yy / 11, seed + 20, 4), 0.05)
    snow.on_mountain(number, inside, (depth + np.clip(ridge[None, :] - ridge.min() - 16, 0, 80) * 0.45) / ragged)
    for s in "LRFS":
        canvas.layer[inside & (side == s)] = canvas.slots[f"{mountain['rock']}:{s}"]


class Land:
    def __init__(self, scene):
        self.scene, self._trees, self._still_ground = scene, None, None
        self.width, self.height = scene["size"]
        self.top = scene["ground_top"]
        self.depth = self.height - self.top + 95
        zz, xx = np.mgrid[0:self.depth, 0:self.width]
        lake, slopes, clearing = scene["lake"], scene["slopes"], scene["clearing"]

        dz = zz - lake["z"]
        dx = xx - lake["x"] + lake["slant"] * dz
        shore = np.hypot(dx / lake["radius_x"], dz / lake["radius_z"])
        shore = shore + lake["ragged"] * 1.6 * fractal(xx / 64, zz / 29, lake["seed"], 4)
        from_cabin = np.hypot(xx - clearing["x"], (zz - clearing["z"]) * 1.7)
        self.near_cabin = np.clip(1 - from_cabin / clearing["radius"], 0, 1)
        self.shore = shore + clearing["push"] * self.near_cabin

        away = np.clip(self.shore - 1, 0, 1.3)
        rise = curve(slopes["rise"], np.arange(self.depth))[:, None]
        scale, seed = slopes["scale"], slopes["seed"]
        crests = 1 - 2.6 * np.abs(fractal(xx / scale, zz / (scale * 0.62), seed, 4))
        height = away * rise
        for peak in slopes["peaks"]:
            wander = 1 + 0.5 * fractal(xx / 35, zz / 21, seed + 7, 3)
            distance = np.hypot(xx - peak["x"], (zz - peak["z"]) * 1.5) / peak["radius"] * wander
            height = np.maximum(height, peak["height"] * np.clip(1 - distance, 0, 1) ** 1.15 + 0.35 * height)
        height = height + slopes["ridges"] * np.clip(crests, -0.4, 1) * np.clip(height / 35, 0, 1)
        height = height * np.clip(away * 2.6, 0, 1) * np.clip((zz + 13) / 40, 0.2, 1)
        flat = np.clip(self.near_cabin * 2.4, 0, 1)
        height = height * (1 - flat) + clearing["height"] * flat
        self.river = scene["river"]
        self.course = Course(self.river["points"], height.shape)
        self.course.carve(height, self.river["banks"])
        valley = (self.course.level > 0.5) & (self.course.distance < self.course.half_width + self.river["banks"])
        self.shore = np.where(valley, np.maximum(self.shore, 1.05), self.shore)
        self.heights = np.where(self.shore < 1, 0, np.maximum(height, 1.0))
        self.rows = np.round(self.top + zz - self.heights).astype(int)
        self.cover = self._forest_cover(zz, xx)
        self.sides = self._facing()
        self.trail, trail_mask = self._lay_trail()
        self.river_mask = self._river_on_screen()
        self.keep_clear = trail_mask | self.river_mask

    def _lay_trail(self):
        points = np.array(self.scene["trail"]["points"], float)
        for _ in range(4):
            a, b = points[:-1], points[1:]
            cut = np.stack([a * 0.75 + b * 0.25, a * 0.25 + b * 0.75], 1).reshape(-1, 2)
            points = np.concatenate([points[:1], cut, points[-1:]])
        steps = np.hypot(*np.diff(points, axis=0).T)
        distance = np.concatenate([[0], np.cumsum(steps)])
        trail, mask = {}, np.zeros((self.height, self.width), bool)

        def visible_ground(x, y):
            reaching = np.nonzero((self.rows[:, x] <= y) & (self.rows[:, x] > y - 40))[0]
            return int(reaching.max()) if len(reaching) else None

        for d in np.arange(0, distance[-1], 0.5):
            cx, cy = np.interp(d, distance, points[:, 0]), np.interp(d, distance, points[:, 1])
            cx += 1.2 * float(smooth_noise(d / 9, 0.5, 171))
            wide = float(np.interp(cy, [90, 290], [1.0, 2.3]))
            for dx in range(-3, 4):
                for dy in range(-2, 3):
                    x, y = round(cx + dx), round(cy + dy)
                    if math.hypot(x - cx, (y - cy) * 1.5) > wide or not inside((self.height, self.width), y, x):
                        continue
                    z = visible_ground(x, y)
                    if z is None or self.shore[z, x] < 1:
                        continue
                    worn = float(hash01(x, y, 172))
                    side = "S" if worn > 0.88 else "T" if worn > 0.6 else "F"
                    trail.setdefault(z, []).append((x, y, f"path:{side}"))
                    mask[y, x] = True
        for n, d in enumerate(np.arange(16, distance[-1] - 6, self.scene["trail"]["lamp_every"])):
            side = 4 if n % 2 else -4
            x = round(float(np.interp(d, distance, points[:, 0]))) + side
            y = round(float(np.interp(d, distance, points[:, 1])))
            z = visible_ground(min(x, self.width - 1), y)
            if z is not None:
                tall = 5 if y > 200 else 4 if y > 130 else 3
                post = [(x, y - up, "gear:F") for up in range(tall)] + [(x, y - tall, f"lamp:{n % 3}")]
                if tall == 5:
                    post.append((x + 1, y - tall, f"lamp:{n % 3}"))
                trail.setdefault(z, []).extend(post)
                mask[y - tall:y + 1, max(x - 1, 0):x + 2] = True
        return trail, mask

    def _river_on_screen(self):
        mask = np.zeros((self.height, self.width), bool)
        for z in range(self.depth):
            wet = (self.course.distance[z] < self.course.half_width[z]) & (self.shore[z] >= 1)
            for rows, cols in self.strips(z):
                mask[rows, cols] = wet[cols]
        return mask

    def strips(self, z):
        for below in range(40):
            rows = self.rows[z] + below
            cols = np.nonzero((rows >= 0) & (rows < self.height))[0]
            yield rows[cols], cols

    def _hides_something(self, x, base, size):
        size = round(size)
        half = max(2, int(size * 0.26))
        place = slice(max(0, base - size - 1), max(0, base + 2)), slice(max(0, x - half), x + half + 1)
        return "river" if self.river_mask[place].any() else "path" if self.keep_clear[place].any() else None

    def _forest_cover(self, zz, xx):
        forest = self.scene["forest"]
        cover = fractal(xx / 45, zz / 23, forest["seed"] + 2, 3) + forest["cover"]
        cover = np.where(self.course.distance < self.course.half_width + 3, -1, cover)
        return np.where(self.shore < 1.03, -1, cover - 3.0 * self.near_cabin)

    def _facing(self):
        smooth = self.heights
        for _ in range(10):
            smooth = (np.roll(smooth, 1, 0) + np.roll(smooth, -1, 0) + np.roll(smooth, 1, 1)
                      + np.roll(smooth, -1, 1) + smooth) / 5
        across, along = np.gradient(smooth, axis=1), np.gradient(smooth, axis=0)
        side = np.where(across > 0.30, "L", np.where(across < -0.30, "R", "F"))
        return np.where(along > 0.9, "S", side)

    def distance_level(self, z, jitter):
        z = z + 26 * jitter
        return np.where(z < 24, 3, np.where(z < 66, 2, np.where(z < 122, 1, 0)))

    def lake_at(self, level):
        return self.shore < level

    def mouth_at(self, level):
        points = np.round(self.course.path).astype(int)
        points = points[(points[:, 0] >= 0) & (points[:, 0] < self.width)]
        return points[self.lake_at(level)[points[:, 1], points[:, 0]].argmax()]

    def river_at(self, flow, level):
        wet = self.course.distance < self.course.half_width * flow
        return wet & ~self._textures().boulder & ~self.lake_at(level)

    def _textures(self):
        if self._still_ground is None:
            zz, xx = np.mgrid[0:self.depth, 0:self.width]
            tone = hash01(xx // 2, zz // 2, 153)
            cracks = np.abs(smooth_noise(xx / 15 + zz / 9, zz / 6 - xx / 25, 158)) < 0.05
            self._still_ground = SimpleNamespace(
                tufts=fractal(xx / 5, zz / 2.2, 151, 2), meadow=fractal(xx / 24, zz / 11, 150, 3), tone=tone,
                ragged=self.course.distance + 2.2 * hash01(xx // 2, zz, 152),
                boulder=(hash01(xx // 2, zz // 2, 154) > 0.90) & (self.course.distance > 1.2),
                drifts=fractal(xx / 13, zz / 5, 157, 3) + 2.2 * (self.shore - 0.95),
                pebble=_choose((tone > 0.8, "T"), (tone > 0.35, "F"), (tone > 0.12, "S"), (None, "D")),
                ice_edge=1 + 0.9 * fractal(xx / 19, zz / 7, 155, 3) + 0.35 * (hash01(xx // 3, zz, 156) - 0.5),
                glaze=_choose((cracks, "S"), (fractal(xx / 16, zz / 3, 159, 2) > 0.12, "T"), (None, "F")),
                icicles=_choose((hash01(xx, zz, 160) > 0.45, "T"), (None, "F")),
                level=self.distance_level(zz, fractal(xx / 21, zz / 7, 160, 3)))
        return self._still_ground

    def ground_slots(self, slots, level, ice_width, flow):
        look, distance, half_width = self._textures(), self.course.distance, self.course.half_width
        result = np.zeros(self.heights.shape, int)

        def put(where, material, sides):
            result[where] = slots[f"{material}:{SIDES[0]}"] + np.broadcast_to(sides, result.shape)[where]

        forest, tufts, lake = self.cover > 0.04, look.tufts, self.lake_at(level)
        ferns = _choose((tufts > 0.22, "F"), (tufts > -0.12, "S"), (None, "D"))
        facing = np.select([self.sides == side for side in SIDES], range(len(SIDES)))
        grass = np.where(tufts > 0.34, SIDES.index("T"), np.where(tufts < -0.36, SIDES.index("S"), facing))
        put(forest & (tufts > 0), "oak", ferns)
        put(forest & (tufts <= 0), "spruce", ferns)
        put(~forest & (look.meadow < -0.2), "grass", grass)
        put(~forest & (look.meadow >= -0.2), "bank", grass)
        beach = self.shore < 1.02
        put(beach, "shore", _choose((tufts > 0.2, "T"), (None, "F")))
        rocks = _choose((look.tone > 0.72, "T"), (look.tone > 0.4, "F"), (look.tone > 0.15, "S"), (None, "D"))
        put((look.ragged < half_width + 2.4) & ~beach, "rock", rocks)
        river = self.river_at(flow, level)
        put(river, "river", SIDES.index("F"))
        dry, sandy = (self.shore < 1) & ~lake & ~river, look.drifts > 0.10
        put(dry & sandy, "shore", _choose((tufts > 0, "T"), (None, "F")))
        put(dry & ~sandy, "bed", look.pebble)
        put(dry & ~sandy & (look.tone > 0.8), "rock", look.pebble)
        ice = lake & (self.shore > level - ice_width * look.ice_edge) & (distance > half_width + 2) & (ice_width > 0)
        put(ice, "ice", look.glaze)
        hanging = (self.course.steep > 1) & (distance < half_width + 1) & ~river
        put(hanging & (ice_width > self.scene["lake"]["ice"] / 2), "ice", look.icicles)
        return np.choose(look.level, [slots.further[n][result] for n in range(4)]), ice

    def trees(self):
        if self._trees is None:
            self._trees = self._plant_trees()
        return self._trees

    def _plant_trees(self):
        forest, found, z, row = self.scene["forest"], [], 2.0, 0
        seed, near_shore = forest["seed"], self._near_shore()
        while z < self.depth:
            size_here = float(curve(forest["size"], z))
            step = max(3.0, size_here * 0.46)
            places = np.arange(int(self.width / step) + 1)
            chances = np.stack([hash01(places, row, seed + n) for n in range(9)], axis=1)
            groves = fractal(places * step / 34, z / 17, seed + 8, 2) * forest["grow_in_groves"]
            for i, chance in enumerate(chances.tolist()):
                x, tz = int((i + chance[0]) * step), int(z + (chance[1] - 0.5) * step * 0.8)
                if not inside(self.heights.shape, tz, x):
                    continue
                if self.cover[tz, x] + 0.16 * (chance[3] - 0.5) < 0:
                    continue
                grove = groves[i] + chance[5]
                if grove < forest["leafy_share"]:
                    kind = "beech" if chance[2] < 0.46 else "oak" if chance[2] < 0.82 else "birch"
                    size = size_here * (0.72 + 0.42 * chance[4])
                else:
                    kind = "spruce" if chance[2] < 0.55 else "fir" if chance[2] < 0.88 else "larch"
                    size = size_here * (0.86 + 0.50 * chance[4])
                if chance[6] < forest["bushes"] * 0.3:
                    kind, size = "bush", size_here * 0.42
                if tz > 133:
                    room = int(self.rows[tz, x] - near_shore[x] + 12)
                    if size > room:
                        kind, size = ("bush", min(size_here * 0.42, room)) if room < 14 else (kind, room)
                base = int(self.rows[tz, x])
                blocked = self._hides_something(x, base, size)
                if blocked == "river" or (blocked and chance[4] < 0.93):
                    kind, size = "bush", max(5, size_here * 0.3)
                    if self._hides_something(x, base, size):
                        continue
                if size < 5:
                    continue
                level = int(self.distance_level(tz, chance[7] - 0.5))
                look = int(chance[8] * 6)
                found.append((tz, 0, x, round(size), kind, level, look))
                gap = int(self.rows[tz, x] - self.rows[max(tz - 1, 0), x])
                for lift in range(5, min(gap, 50), 5):
                    if self._hides_something(x, base - lift, size):
                        continue
                    found.append((tz, -lift, x + lift % 3 - 1, round(size), kind, level, (look + lift) % 6))
            z += max(2.0, step * 0.62)
            row += 1
        return sorted(found)

    def _near_shore(self):
        wet = np.where(self.shore < 1, self.rows, 0)
        return wet.max(axis=0)


def _choose(*options):
    *tests, (_, otherwise) = options
    result = SIDES.index(otherwise)
    for test, side in reversed(tests):
        result = np.where(test, SIDES.index(side), result)
    return result


def paint_land(canvas, bare, land):
    tops = land.heights.copy()
    trees = iter(enumerate(land.trees()))
    (number, tree), stamps = next(trees, (0, None)), {}
    for z in range(land.depth):
        strips = list(land.strips(z))
        for page in (canvas, bare):
            for at in strips:
                page.layer[at], page.owner[at] = EMPTY, -1
                page.depth[at], page.ground_z[at], page.ground[at] = z, z, 1
            for x, y, name in land.trail.get(z, ()):
                level = int(land.distance_level(z, 0))
                page.layer[y, x] = canvas.slots.further[level][canvas.slots[name]]
                page.depth[y, x], page.ground[y, x], page.owner[y, x] = z, 0, -1
        while tree and tree[0] <= z:
            _paint_tree(bare, land, tree, number, False, stamps)
            picture, left = _paint_tree(canvas, land, tree, number, True, stamps)
            _raise_tops(tops, land, tree, picture, left)
            number, tree = next(trees, (0, None))
    return tops


def _paint_tree(canvas, land, planted, number, leaves, stamps):
    z, lift, x, size, kind, level, look = planted
    x = clamp(x, 0, canvas.width - 1)
    slope, slots = str(land.sides[z, x]), canvas.slots
    leaves = leaves or not drops_leaves(kind, size, look)
    key = (kind, size, look, leaves, slope, level)
    if key not in stamps:
        shape = (kind, size, look, leaves)
        if shape not in stamps:
            stamps[shape] = tree_picture(slots, *shape)
        stamps[key] = slots.further[level][slots.on_slope[slope][stamps[shape]]]
    picture = stamps[key]
    left, top = x - picture.shape[1] // 2, int(land.rows[z, x]) + lift - picture.shape[0] + 1
    canvas.shadow_behind(picture, left, top)
    canvas.stamp(picture, left, top, z, number)
    return picture, left


def _raise_tops(tops, land, planted, picture, left):
    z, lift, x = planted[:3]
    width = tops.shape[1]
    x = clamp(x, 0, width - 1)
    outline = np.where((picture != EMPTY).any(axis=0), picture.shape[0] - (picture != EMPTY).argmax(axis=0), 0)
    first, last = max(0, left), min(width, left + picture.shape[1])
    here = land.heights[z, x] - lift + outline[first - left:last - left]
    tops[z, first:last] = np.maximum(tops[z, first:last], np.where(outline[first - left:last - left] > 0, here, 0))
