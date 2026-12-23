import math

import numpy as np

from .canvas import BAYER
from .noise import fractal, hash01
from .tools import clamp

ELEVATOR_STEPS = 16
SHADOW_EDGE = 0.10
UNLIT = 0.05
EXTRA = 60


def elevator_step(scene, y):
    return int((scene["elevator"]["base_y"] - y) / 6) % ELEVATOR_STEPS


class Sky:
    def __init__(self, scene, slots):
        self.scene, self.slots = scene, slots
        self.width, self.height = scene["size"][0], scene["horizon"]
        self.yy, self.xx = np.mgrid[-EXTRA:self.height, 0:self.width]
        self.dither = BAYER[self.yy % 4, self.xx % 4]
        self.fx, self.fy = self.xx.astype(float), self.yy.astype(float)
        self.depth = np.clip(self.yy / self.height, 0, 1)
        self.items = np.zeros(self.yy.shape, int)
        self._stars()
        self.behind_rings = self.items.copy()
        self._rings()
        only_rings = self.items.copy()
        self._elevator_glow()
        self._last_key, self._last_look = None, None
        self.open = self.items == only_rings
        self.in_rings &= self.open

    def paint(self, sun, night, moon, clouds):
        key = sun, night, moon and moon.angle
        if key != self._last_key:
            self._last_key, self._last_look = key, self._behind_clouds(sun, night, moon)
        items, band = self._last_look
        sky, rows = items + band, len(clouds)
        sky[:rows] = np.where(clouds > 0, clouds + band[:rows], sky[:rows])
        return sky

    def _behind_clouds(self, sun, night, moon):
        path, bands = self.scene["sun_path"], self.slots.bands
        distance = np.hypot(self.fx - sun[0], self.fy - sun[1])
        low = clamp((sun[1] - 47) / 80, 0.12)
        glow, depth = 1 - distance / path["glow"], self.depth.copy()
        near_sun = glow > 0
        depth[near_sun] += glow[near_sun] ** 1.6 * 0.42 * low
        band = np.clip(np.floor(depth * (bands - 1) + self.dither), 0, bands - 1).astype(int)
        disc = distance <= path["radius"] + 0.3
        items = self.items
        if night is not None:
            items = np.where(self.in_rings, self._dust(self.in_rings, self.ring_density, night), items)
        if moon:
            items = items.copy()
            near = self.in_rings & moon.reaches(self.ring_distance, self.ring_angle)
            pulled = moon.pull(self.ring_distance[near], self.ring_angle[near])
            items[near] = self._dust(near, self._density_at(pulled), night)[near]
            body, light = moon.look(self.xx, self.yy, self.open, self._sunlight(night, moon.angle, moon.distance))
            disc &= ~body
            items[body] = light
        return np.where(disc, self.slots.sky_family["sun"] * bands, items), band

    def _put(self, where, name):
        self.items[where] = self.slots.sky_family[name] * self.slots.bands

    def _stars(self):
        for i in range(self.scene["stars"]):
            x = int(hash01(i, 1, 5) * self.width)
            y = int(hash01(i, 2, 5) ** 1.1 * (self.scene["horizon"] - 8 + EXTRA))
            self._put((y, x), "star_bright" if hash01(i, 3, 5) > 0.72 else "star_dim")

    def _rings(self):
        rings = self.scene["rings"]
        latitude, tilt = math.radians(rings["latitude"]), math.radians(rings["tilt"])
        right, up = self.xx - rings["x"], rings["horizon_y"] - self.yy
        sideways = np.radians((right * math.cos(tilt) - up * math.sin(tilt)) / rings["per_degree"][0])
        height = np.radians((right * math.sin(tilt) + up * math.cos(tilt)) / rings["per_degree"][1])

        ahead, aside = np.cos(height) * np.cos(sideways), np.cos(height) * np.sin(sideways)
        out = ahead * math.sin(latitude) + np.sin(height) * math.cos(latitude)
        north = -ahead * math.cos(latitude) + np.sin(height) * math.sin(latitude)
        reach = np.where(north < -1e-6, math.sin(latitude) / np.maximum(-north, 1e-6), np.inf)
        with np.errstate(invalid="ignore"):
            px, py = math.cos(latitude) + reach * out, reach * aside
            distance = np.hypot(px, py)
            self.ring_angle = np.arctan2(py, px)
        radii = [distance for distance, _ in rings["density"]]
        seen = (height > 0) & np.isfinite(distance) & (distance > radii[0]) & (distance < radii[-1])
        self.ring_distance = np.where(seen, distance, 0)
        self.ring_density = self._density_at(self.ring_distance)
        self.ring_shades = self.slots.shades("ring")
        self.in_rings = seen
        self.items = np.where(seen, self._dust(seen, self.ring_density, None), self.items)

    def _density_at(self, distance):
        radii, thickness = zip(*self.scene["rings"]["density"])
        uneven = fractal(distance / 0.045, 0.5, 302, 3)
        return np.interp(distance, radii, thickness) * (1 + 0.34 * uneven)

    def _dust(self, where, density, night):
        if density.shape != where.shape:
            whole = np.zeros(where.shape)
            whole[where] = density
            density = whole
        sunlight = self._sunlight(night, self.ring_angle, self.ring_distance)
        shade = np.floor(density * sunlight * self.ring_shades + self.dither)
        shade = np.clip(shade, 0, self.ring_shades).astype(int)
        first = self.slots.sky_family["ring_1"]
        return np.where(shade > 0, (first + shade - 1) * self.slots.bands, self.behind_rings)

    def _sunlight(self, night, angle, distance):
        if night is None:
            return 1.0
        around = angle - math.pi * (night - 0.5)
        off_center = distance * np.abs(np.sin(around))
        sunlight = np.clip((off_center - self.scene["rings"]["shadow"]) / SHADOW_EDGE, UNLIT, 1)
        return np.where(np.cos(around) > 0, sunlight, 1)

    def _elevator_glow(self):
        tower = self.scene["elevator"]
        for y in range(-self.scene["view_up"], tower["base_y"]):
            for dx in (-2, -1, 1, 2):
                if abs(dx) == 1 or (y + dx) % 2 == 0:
                    glow = f"halo:{elevator_step(self.scene, y)}"
                    self.items[y + EXTRA, tower["x"] + dx] = self.slots.sky_family[glow]
