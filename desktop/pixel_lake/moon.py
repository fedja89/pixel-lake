import math

import numpy as np


class Moon:
    def __init__(self, scene, slots, sky, angle, sun_angle, sun):
        self.settings, self.angle, self.sun = scene["moon"], angle, sun
        self.distance = self.settings["distance"]
        self.latitude, self.sun_angle = math.radians(scene["rings"]["latitude"]), sun_angle
        self.shades = slots.shades("moon")
        self.first, self.bands = slots.sky_family["moon_1"], slots.bands
        self.x, self.y = place_on_screen(sky, self.distance, angle)

    @staticmethod
    def angle_at(scene, hour):
        moon = scene["moon"]
        turns = (hour - moon["highest"]) * moon["passes"] / 24
        return -2 * math.pi * (turns - round(turns))

    def reaches(self, distance, angle):
        waves = self.settings["waves"]
        return (np.abs(distance - self.distance) < 0.16) & (np.abs(angle - self.angle) < 4 * waves["reach"])

    def pull(self, distance, angle):
        waves = self.settings["waves"]
        ahead = self.angle - angle
        inside = distance < self.distance
        along = np.where(inside, ahead, -ahead)
        height = np.where(along > 0, np.exp(-along / waves["reach"]), 0) * waves["height"]
        height *= np.clip(1.6 - np.abs(distance - self.distance) / 0.10, 0, 1)
        wave = height * np.sin(2 * math.pi * along / waves["length"])
        return distance + np.where(inside, -wave, wave)

    def look(self, xx, yy, open_sky, sunlight):
        radius = self.settings["radius"]
        body = ((xx - self.x) ** 2 + (yy - self.y) ** 2 <= radius ** 2) & open_sky
        u, v = (xx[body] - self.x) / radius, (yy[body] - self.y) / radius
        facing = np.sqrt(np.clip(1 - u ** 2 - v ** 2, 0, 1))
        toward = math.hypot(self.sun[0] - self.x, self.sun[1] - self.y) or 1
        side = (u * (self.sun[0] - self.x) + v * (self.sun[1] - self.y)) / toward
        full = self._fullness()
        light = math.sqrt(1 - full ** 2) * side + full * facing
        shade = np.ceil(np.clip(light * 1.5 + 0.1, 0, 1) * sunlight * self.shades).astype(int)
        return body, np.where(shade > 0, (self.first + shade - 1) * self.bands, 0)

    def _fullness(self):
        moon = np.array([self.distance * math.cos(self.angle), self.distance * math.sin(self.angle), 0])
        sight = moon - np.array([math.cos(self.latitude), 0, math.sin(self.latitude)])
        sun = np.array([math.cos(self.sun_angle), math.sin(self.sun_angle), 0])
        return float(-(sight @ sun) / np.linalg.norm(sight))


def place_on_screen(sky, distance, angle):
    off = np.where(sky.ring_distance > 0,
                   np.hypot(sky.ring_distance - distance, (sky.ring_angle - angle) * distance), 9)
    row, col = np.unravel_index(np.argmin(off), off.shape)
    return (int(col), int(sky.yy[row, 0])) if off[row, col] < 0.03 else (-999, -999)
