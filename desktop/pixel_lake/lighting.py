import math
import re

import numpy as np

from .seasons import SEASONS
from .tools import clamp

SIDES = "LRFSTD"
TINT = {"S": np.array([0.74, 0.82, 0.92]), "T": np.array([1.05, 1.05, 1.04]), "D": np.array([0.46, 0.56, 0.72])}
LEAF_TIP = np.array([1.04, 1.05, 0.80])
TURNS = {"": 0, "_early": -7, "_late": 7}
FAR_HAZE = (None, 0.13, 0.25, 0.38)
LAKE_TONES = {"deep": (0.50, 0.00), "plain": (0.95, 0.06), "edge": (1.00, 0.62)}
REFLECTED, REFLECTED_LIGHT, REFLECTED_DARK, SHADED = range(1, 5)


def rgb(text):
    return np.array([int(text[i:i + 2], 16) for i in (1, 3, 5)], float)


def mix(a, b, amount):
    return a + (b - a) * amount


class Slots:
    def __init__(self, materials, sky_bands):
        self.bands = sky_bands
        self.sky_objects = {}
        for name, item in materials["sky_objects"].items():
            shades = item.get("shades") if name[0] != "_" else 0
            if shades is None:
                self.sky_objects[name] = item
            for n in range(1, (shades or 0) + 1):
                self.sky_objects[f"{name}_{n}"] = {**item, "day": item["day"] * n / shades,
                                                   "night": item["night"] * n / shades}
        clouds = [n + 1 for n, name in enumerate(self.sky_objects) if re.fullmatch(r"cloud_\d", name)]
        self._in_front = np.isin(np.arange(2 + len(self.sky_objects)), clouds)
        self.materials, under_snow = {}, {}
        for name, item in materials["materials"].items():
            self._add_material(name, item, under_snow)
        self.lights = {k: v for k, v in materials["lights"].items() if k[0] != "_"}
        self.sky_family = {name: i + 1 for i, name in enumerate(self.sky_objects)}
        self.names = {}
        self.count = self.sky_count = sky_bands * (1 + len(self.sky_objects))
        for name in self.materials:
            for side in SIDES:
                self._add(f"{name}:{side}")
        for name, light in self.lights.items():
            if light["off"] is None:
                for step in range(light["steps"]):
                    self.sky_family[f"{name}:{step}"] = None
            else:
                for step in range(light["steps"]):
                    self._add(f"{name}:{step}")
        self._add("glint")
        for tone in LAKE_TONES:
            self._add(f"lake:{tone}")
        for name in [n for n, v in self.sky_family.items() if v is None]:
            self.sky_family[name] = self.count
            self.count += sky_bands
        self.darker = self._swap_sides({"T": "S", "L": "S", "R": "S", "F": "S", "S": "D"})
        self.on_slope = {"F": self._swap_sides({}), "S": self._swap_sides({"T": "F", "L": "S", "R": "S", "F": "S"}),
                         "L": self._swap_sides({"F": "L", "R": "F"}), "R": self._swap_sides({"F": "R", "L": "F"})}
        self.further = [self._unchanged() for _ in range(4)]
        for name in self.materials:
            if "~" in name:
                near, level = name.split("~")
                for side in SIDES:
                    self.further[int(level)][self[f"{near}:{side}"]] = self[f"{name}:{side}"]
        self.snowy = self._unchanged()
        for name, white in under_snow.items():
            for side in SIDES:
                self.snowy[self[f"{name}:{side}"]] = self[f"{white}:{side}"]

    def open_sky(self, picture):
        family = np.minimum(picture // self.bands, len(self._in_front) - 1)
        return (picture < self.sky_count) & ~self._in_front[family]

    def shades(self, name):
        return sum(other.startswith(f"{name}_") for other in self.sky_objects)

    def _add_material(self, name, item, under_snow):
        versions = {name: item}
        if "turns" in item:
            versions = {name + when: {**item, "turns": item["turns"] + days} for when, days in TURNS.items()}
        same = {key: item[key] for key in ("haze", "lantern", "fades") if key in item}
        snow = item.get("snow", "")
        white = f"{name}_snow" if snow.startswith("#") else snow
        covered = {version: white for version in versions if white}
        if white and white != snow:
            versions[white] = {**same, "color": snow}
        if "tip_snow" in item:
            versions[f"{name}_tip"] = item
            versions[f"{name}_tip_snow"] = {**same, "color": item["tip_snow"]}
            covered[f"{name}_tip"] = f"{name}_tip_snow"
        self.materials.update(versions)
        under_snow.update(covered)
        for level in (1, 2, 3) if item.get("fades") else ():
            self.materials.update({f"{v}~{level}": {**look, "haze": FAR_HAZE[level]} for v, look in versions.items()})
            under_snow.update({f"{v}~{level}": f"{w}~{level}" for v, w in covered.items()})

    def _unchanged(self):
        return np.append(np.arange(self.count), -1)

    def _swap_sides(self, changes):
        table = self._unchanged()
        for name in self.materials:
            for side, other in changes.items():
                table[self[f"{name}:{side}"]] = self[f"{name}:{other}"]
        return table

    def _add(self, name):
        self.names[name] = self.count
        self.count += 1

    def __getitem__(self, name):
        return self.names[name]


class Lighting:
    def __init__(self, lighting, slots):
        self.data = lighting
        self.slots = slots
        self.lantern, self.ringshine = rgb(lighting["lantern"]), rgb(lighting["ringshine"])
        self.table, self._today = self._material_table(), (None, None)
        self.keyframes = [{**frame, "sky": np.array([rgb(color) for color in frame["sky"]]),
                           **{key: rgb(frame[key]) for key in ("ambient", "sun", "water")}}
                          for frame in lighting["keyframes"]]
        self.sky_looks = [(slots.sky_family[name] * slots.bands, rgb(item["color"]), item)
                          for name, item in slots.sky_objects.items()]
        self.glows = {name: {**item, "color": rgb(item["color"]), "off": item["off"] and rgb(item["off"]) / 255}
                      for name, item in slots.lights.items()}

    def _material_table(self):
        slots, rows = self.slots, []
        for name, item in slots.materials.items():
            looks = {season: rgb(item.get(season, item["color"])) / 255 for season in SEASONS}
            if "winter" not in item and not item.get("worn"):
                looks["winter"] = looks["autumn"]
            for side in SIDES:
                tints = [LEAF_TIP if side == "T" and item.get("foliage") and season != "winter" else TINT.get(side, 1.0)
                         for season in SEASONS]
                rows.append((slots[f"{name}:{side}"], SIDES.index(side), item.get("haze", 0),
                             item.get("lantern", 0) * 0.75 * (0.45 if side in "SD" else 1.0),
                             item.get("turns", 0), bool(item.get("worn")),
                             [looks[season] * tint for season, tint in zip(SEASONS, tints)]))
        where, side, haze, lantern, turns, worn, looks = zip(*rows)
        return (np.array(where), np.array(side), np.array(haze)[:, None], np.array(lantern)[:, None],
                np.array(turns), np.array(worn), np.array(looks))

    def _colors_on(self, season):
        if self._today[0] != season.day:
            turns, worn, looks = self.table[4:]
            shares = season.shares(season.day - turns).T
            shares[worn] = [name == season.clothes for name in SEASONS]
            self._today = season.day, (looks * shares[:, :, None]).sum(axis=1)
        return self._today[1]

    def sun_progress(self, hour, season):
        rise, set_ = season.sun_hours
        return (hour - rise) / (set_ - rise)

    def keyframe_hours(self, season):
        rise, set_ = season.sun_hours
        anchors = {"midnight": 0.0, "sunrise": rise, "noon": (rise + set_) / 2, "sunset": set_}
        timed = [((anchors[k["at"][0]] + k["at"][1]) % 24, k) for k in self.keyframes]
        return sorted(timed, key=lambda pair: pair[0])

    def light_at(self, hour, season):
        hour %= 24
        timed = self.keyframe_hours(season)
        after = next((i for i, (h, _) in enumerate(timed) if h > hour), 0)
        (h0, a), (h1, b) = timed[after - 1], timed[after]
        amount = ((hour - h0) % 24) / (((h1 - h0) % 24) or 24)
        light = {key: mix(a[key], b[key], amount) for key in ("ambient", "sun", "water")}
        light["night"] = mix(a["night"], b["night"], amount)
        light["sky"] = mix(a["sky"], b["sky"], amount)
        light["name"] = (a if amount < 0.5 else b)["name"]
        return light

    @staticmethod
    def _through_clouds(light, overcast, rain, storm, flash):
        if overcast:
            for name, strength in (("sky", 0.62), ("water", 0.55), ("ambient", 0.35)):
                grey = light[name] @ np.array([0.3, 0.55, 0.15])
                grey = np.multiply.outer(grey, np.array([0.86, 0.90, 0.96]))
                light[name] = mix(light[name], grey, strength * overcast)
            light["sun"] = light["sun"] * (1 - 0.72 * overcast)
            for name, strength in (("sky", 0.24), ("water", 0.22), ("ambient", 0.14)):
                light[name] = light[name] * (1 - strength * (rain + storm))
        if flash:
            light["sky"] = mix(light["sky"], np.array([206, 210, 238]), 0.60 * flash)
            light["water"] = mix(light["water"], np.array([150, 160, 196]), 0.45 * flash)
            light["ambient"] = np.minimum(light["ambient"] + flash * np.array([88, 96, 128]), 215)
        return light

    @staticmethod
    def pulse(light, step, seconds):
        phase = seconds / light["pulse"] - step / light["steps"]
        wave = (0.5 + 0.5 * math.cos(2 * math.pi * phase)) ** 3
        return light["floor"] + (1 - light["floor"]) * wave

    def palette(self, hour, season, seconds, overcast=0.0, rain=0.0, snow=0.0, storm=0.0, flash=0.0, greeting=0.0):
        slots, light = self.slots, self._through_clouds(self.light_at(hour, season), overcast, rain, storm, flash)
        night, sun = light["night"], light["sun"]
        ambient = light["ambient"] + self.ringshine * night
        colors = np.zeros((slots.count, 3))
        bands = slots.bands

        stops = np.linspace(0, 1, len(light["sky"]))
        where = np.linspace(0, 1, bands)
        sky = np.stack([np.interp(where, stops, light["sky"][:, c]) for c in range(3)], axis=1)
        colors[:bands] = sky
        for start, color, item in self.sky_looks:
            if "sunlit" in item:
                color = mix(color, np.minimum(sun * 1.5 + 40, 255), item["sunlit"])
                color = color * (1 - 0.10 * rain - 0.30 * storm) + 70 * flash
            colors[start:start + bands] = mix(sky, np.minimum(color, 255), mix(item["day"], item["night"], night))

        haze_color = mix(light["sky"][3], light["sky"][2], 0.35)
        side = clamp(2 * self.sun_progress(hour, season) - 1, -1)
        side *= 1 - night
        share = {"L": max(0.1, 0.6 - 0.55 * side), "R": max(0.1, 0.6 + 0.55 * side),
                 "F": 0.45, "S": -0.25, "T": 0.95, "D": -0.35}
        where, facing, haze, lantern = self.table[:4]
        base = self._colors_on(season)
        haze = np.minimum(haze * (1 + 0.9 * rain + 1.1 * snow), 0.85)
        sunlight = np.array([share[s] for s in SIDES])[facing][:, None]
        shaded_light = np.minimum(sunlight, self.data["shadows"]["light_left"])
        shaded_light = mix(shaded_light, sunlight, night)

        def lit(amount):
            received = ambient + sun * amount + self.lantern * lantern * night
            return mix(base * np.clip(received * 1.12, 0, 290), haze_color, haze)

        colors[where], in_shade = lit(sunlight), lit(shaded_light)

        for name, item in self.glows.items():
            color, strength = item["color"], mix(item["day"], item["night"], max(night, 0.8 * rain, 0.6 * snow))
            for step in range(item["steps"]):
                amount = strength * self.pulse(item, step, seconds)
                if name in ("elevator", "halo"):
                    amount = mix(amount, 0.4 * strength + 0.6 * amount, greeting)
                if item["off"] is None:
                    start = slots.sky_family[f"{name}:{step}"]
                    colors[start:start + bands] = mix(sky, color, amount)
                else:
                    off = item["off"] * ambient
                    off = mix(off, haze_color, item.get("haze", 0))
                    colors[slots[f"{name}:{step}"]] = mix(off, color, amount)

        bolt = slots["bolt:0"]
        colors[bolt] = mix(sky[bands // 2], self.glows["bolt"]["color"], min(2.2 * flash, 0.75))

        colors[slots["glint"]] = mix(np.minimum(sun * 1.1 + 130, 255), self.lantern, night)

        for tone, (strength, shine) in LAKE_TONES.items():
            colors[slots[f"lake:{tone}"]] = mix(light["water"] * strength, light["sky"][4], shine)

        shaded = colors.copy()
        shaded[where] = in_shade
        red, green, blue = np.concatenate([self._with_reflections(c, light) for c in (colors, shaded)]).T
        return red << 16 | green << 8 | blue

    @staticmethod
    def _with_reflections(colors, light):
        water = light["water"]
        reflected = mix(colors * 0.80, water, 0.42)
        variants = [colors, reflected, mix(reflected, light["sky"][4], 0.22), mix(reflected, water * 0.7, 0.30)]
        return np.clip(np.concatenate(variants), 0, 255).astype(np.uint32)
