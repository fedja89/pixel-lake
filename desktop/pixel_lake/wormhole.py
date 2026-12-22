import math

import numpy as np

from .canvas import BAYER
from .noise import hash01
from .tools import clamp, inside, smoothstep

TURN, LENGTH = 512, 512


def shades(colors, steps):
    stops = np.array([[int(color[i:i + 2], 16) for i in (1, 3, 5)] for color in colors])
    at = np.linspace(0, len(stops) - 1, steps)
    red, green, blue = (np.interp(at, range(len(stops)), stops[:, n]).astype(np.uint32) for n in range(3))
    return red << 16 | green << 8 | blue


class Wormhole:
    def __init__(self, settings, size):
        self.settings, (self.width, self.height) = settings, size
        yy, xx = np.mgrid[0:self.height, 0:self.width]
        x, y = xx - self.width / 2 + 0.5, yy - self.height / 2 + 0.5
        self.radius = np.hypot(x, y)
        self.furthest = math.hypot(self.width, self.height) / 2
        along = (settings["depth"] * np.log(self.radius)).astype(int) % LENGTH
        around = np.floor(np.arctan2(y, x) / (2 * math.pi) * TURN).astype(int) % TURN
        self.cells = along * TURN + around
        self.clear = np.clip((self.radius - 12) / 130, 0, 1)
        self.dither = BAYER[yy % 4, xx % 4]
        self.dust, self.tint = self._cloud(70, 34, 900), self._cloud(90, 60, 901)
        self.dust_colors = np.concatenate([shades(colors, settings["shades"]) for colors in settings["dust"]])
        self.glow = shades(settings["glow"], settings["shades"])
        self.star_colors = np.array([shades(["#000000", color], 8) for color in settings["star_colors"]])
        star = np.arange(settings["stars"])
        self.star = [hash01(star, n, 902) for n in range(4)]

    def _cloud(self, long, wide, seed):
        row, column = np.fft.fftfreq(LENGTH)[:, None], np.fft.fftfreq(TURN)[None, :]
        grain = np.fft.fft2(hash01(*np.indices((LENGTH, TURN)), seed) - 0.5)
        cloud = 0
        for size in (1, 0.45, 0.2):
            part = np.fft.ifft2(grain * np.exp(-20 * ((row * long * size) ** 2 + (column * wide * size) ** 2))).real
            cloud = cloud + size * part / part.std()
        return cloud

    def mouth(self, seconds):
        near, far = self.settings["mouth"]
        return far + (near - far) * (1 - math.exp(-seconds / 5))

    def opening(self, age):
        return smoothstep(clamp(age / self.settings["opens"]))

    def frame(self, seconds, scene=None, age=0.0):
        mouth = self.mouth(seconds)
        result = self._dust(seconds)
        self._stars(result, seconds, mouth)
        reach = mouth + self.opening(age) * (self.furthest + self.settings["rim"] - mouth)
        self._rim(result, reach)
        beyond = self.radius < reach
        result[beyond] = self.glow.take((1.5 + 2 * self.dither[beyond]).astype(int))
        if scene is not None:
            beyond &= self.dither < age / 0.8
            result[beyond] = scene[beyond]
        return result

    def _dust(self, seconds):
        s = self.settings
        steps, part = divmod(seconds * s["dust_speed"], 1)
        dust, tint = (np.roll(cloud, int(steps), 0) * (1 - part) + np.roll(cloud, int(steps) + 1, 0) * part
                      for cloud in (self.dust, self.tint))
        light = np.clip(dust.take(self.cells) * 0.16 + 0.12, 0, 0.99) * self.clear
        shade = np.clip(light * (s["shades"] - 1) + self.dither, 0, s["shades"] - 1).astype(int)
        other = tint.take(self.cells) > 1.2 * (self.dither - 0.5)
        return self.dust_colors.take(shade + s["shades"] * other)

    def _stars(self, result, seconds, mouth):
        angle, spread, start, look = self.star
        left = 1 - (start + seconds * self.settings["star_speed"]) % 1
        away = 26 * (0.15 + 2.2 * spread) / (left + 0.02)
        away = (away + np.sqrt(away ** 2 + 4 * mouth ** 2)) / 2
        bright = np.clip((1 - left) * 2.2, 0, 1) * (0.35 + 0.65 * look)
        colors = self.star_colors[(look * 97).astype(int) % len(self.star_colors), (bright * 7.99).astype(int)]
        x = np.floor(self.width / 2 + away * np.cos(2 * math.pi * angle)).astype(int)
        y = np.floor(self.height / 2 + away * np.sin(2 * math.pi * angle)).astype(int)
        for dx, dy, shown in ((0, 0, bright > 0.1), (1, 0, left < 0.22), (0, 1, left < 0.22), (1, 1, left < 0.22)):
            ok = inside(result.shape, y + dy, x + dx) & shown
            result[y[ok] + dy, x[ok] + dx] = colors[ok]

    def _rim(self, result, reach):
        wide = self.settings["rim"] * clamp(reach / 90, 0.22)
        light = 1 - (self.radius - reach) / wide + 0.35 * (self.dither - 0.5)
        rim = light > 0.3
        result[rim] = self.glow.take((light[rim] * (len(self.glow) - 1)).astype(int), mode="clip")
