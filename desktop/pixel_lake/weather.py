import math

from .noise import hash01
from .tools import clamp, smoothstep

HOURS = 365 * 24
KINDS = {"clouds": 600, "wind": 601, "rain": 602, "storm": 603}


class Weather:
    def __init__(self, settings):
        self.settings = settings
        self.seed, self.forced, self.clear_until = 0, None, 0.0
        self.clouds = self.wind = self.rain = self.storm = self.flurry = None
        self.cold = 0.0
        self.drift = 0.0
        self.gusts = 0.0
        self._last = None

    @property
    def overcast(self):
        return clamp((self.clouds - 0.75) / 0.25)

    @property
    def _falling(self):
        return clamp(self.overcast * 1.6 - 0.6) * self.rain

    @property
    def raining(self):
        return self._falling * (1 - self.cold)

    @property
    def snowing(self):
        return max(self._falling, self.flurry) * self.cold

    @property
    def thunder(self):
        return clamp(self.raining * 2 - 0.6) * self.storm

    def forecast(self, what, day, hour, season):
        item = self.settings[what]
        cells = round(HOURS / item["hours"])
        at = (day * 24 + hour) / HOURS * cells
        cell, way = math.floor(at), at % 1
        a, b = (float(hash01((cell + n) % cells, self.seed, KINDS[what])) for n in (0, 1))
        way = smoothstep(way)
        value = season.mix(item["average"]) + item["spread"] * (a + (b - a) * way - 0.5)
        if what == "storm":
            value = (value - 0.6) * 5
        return clamp(value)

    def advance(self, day, hour, season, seconds):
        kind = "clear" if seconds < self.clear_until else self.forced
        goal = self.settings["kinds"].get(kind) or {
            what: self.forecast(what, day, hour, season) for what in KINDS}
        if not kind and min(goal["clouds"], goal["rain"]) > 0.5:
            goal["wind"] = max(goal["wind"], 0.8 * goal["storm"])
            goal["rain"] = max(goal["rain"], goal["storm"])
        goal = {**goal, "flurry": 0.0}
        self.cold = clamp((season.snow - 0.2) / 0.2)
        if not kind and season.festive and self.cold > 0.5:
            open_sky = self.settings["holidays"]
            dry, wet = open_sky["air"]
            goal["flurry"] = open_sky["snow"] * smoothstep(clamp((goal["rain"] - dry) / (wet - dry)))
            goal["clouds"] *= open_sky["clouds"]
        passed = 0 if self._last is None else clamp(seconds - self._last)
        ease = 1 if self._last is None else passed / self.settings["ease"]
        self._last = seconds
        for what, value in goal.items():
            now = getattr(self, what)
            setattr(self, what, value if now is None or ease == 1 else now + clamp(value - now, -ease, ease))
        calm, storm = self.settings["sky"]["speed"]
        self.drift += passed * (calm + (storm - calm) * self.wind)
        self.gusts += passed * self.settings["trees"]["gust"][1] * (0.35 + 0.65 * self.wind)

    def skip_ahead(self):
        self._last = None

    def choose(self, kind):
        self.forced, self.clear_until = kind, 0.0

    def next_kind(self):
        kinds = [None, *self.settings["kinds"]]
        self.choose(kinds[(kinds.index(self.forced) + 1) % len(kinds)])
