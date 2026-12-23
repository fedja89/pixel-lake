import json
import math
from pathlib import Path
from types import SimpleNamespace

import numpy as np

from .battleship import Battleship
from .birds import Birds, Treetops
from .canvas import EMPTY, Landscape
from .clouds import Clouds, CloudShadows, Swaying
from .land import Land, paint_land, paint_mountain
from .landmarks import (chimney_top, paint_boat, paint_cabin, paint_christmas_tree, paint_city, paint_dock, paint_path,
                        paint_tree_glow, paint_woodpile)
from .falling import Rain, Snowfall
from .fireworks import Fireworks
from .fisherman import Fisherman, Smoke
from .floating import FloatingTowers
from .lake_life import LakeLife
from .leaves import Leaves
from .lighting import SHADED, Lighting, Slots
from .lightning import Lightning
from .moon import Moon
from .noise import hash01
from .river import River
from .seasons import Year
from .shadows import Shadows
from .sky import EXTRA, Sky, elevator_step
from .snow import SnowMap
from .sun import place_of_zone, sun_table
from .tools import Preparation, Steps, clamp
from .trees import drops_leaves
from .water import Lake, Mirror
from .weather import Weather

SHARED = Path(__file__).resolve().parents[2] / "shared"


def load(name):
    return json.loads((SHARED / name).read_text(encoding="utf-8"))


class Scene:
    def __init__(self):
        self.data = load("scene.json")
        self.sprites = load("sprites.json")
        self.width, self.height = self.data["size"]
        self.view_up = self.data["view_up"]
        self.slots = Slots(load("materials.json"), self.data["sky_bands"])
        self.lighting = Lighting(load("lighting.json"), self.slots)
        self.sky = Sky(self.data, self.slots)
        self.land = Land(self.data)
        self.weather = Weather(load("weather.json"))
        self.clouds = Clouds(self.weather.settings, self.data, self.slots)
        self.rain = Rain(self.weather.settings["falling"], self.slots)
        self.snowfall = Snowfall(self.weather.settings["falling"], self.slots)
        self.lightning = Lightning(self.weather.settings, self.data, self.slots)
        self.battleship = Battleship(self.data, self.slots)
        self.fireworks, self.dark = Fireworks(self.data, self.slots), False
        self.floating = FloatingTowers(self.data, self.slots)
        self.cloud_shadows = CloudShadows(self.weather.settings, self.land.depth, self.height, self.width)
        self.year = Year(load("seasons.json"), self.lighting.data["sun_hours"])
        self.calendar_year, self.clock = None, None
        self._world = None
        self._stage, self._place = None, None
        self.shadows_wait = 0
        self.unhurried, self.behind, self._coming, self._kept = False, False, None, {}
        self._dressed = {}
        self.life = LakeLife(self.data, self.slots, self.sprites)
        self.birds = Birds(self.data["birds"], self.slots, self.sprites)
        self.fisherman = Fisherman(self.data, self.slots, self.sprites)
        group = self.data["homestead"]
        x, y = chimney_top(group["cabin"])
        self.smoke = Smoke(self.data["smoke"], self.slots,
                           (group["x"] + (-x if group["facing"] == "left" else x), group["y"] + y))
        self._last_key, self._last_still, self._last_moon = None, None, (None, None)
        self._last_lake_key, self._last_river_key, self._last_water = None, None, None
        self._last_sway_key, self._last_sway, self._last_swayed = None, None, None
        self._last_shade_key, self._last_shade = None, None

    def reseed(self, seed):
        self.lightning.seed = self.battleship.seed = seed % 100000
        self.weather.seed = self.life.seed = self.birds.seed = self.fisherman.seed = seed

    def begin_year(self, year, place=None):
        self.calendar_year = self.weather.seed = self.battleship.seed = year
        self.year.follow_sun(sun_table(year, place or place_of_zone()))

    def can(self, what):
        return {"fireworks": self.dark, "man": self.fisherman.place in ("dock", "lawn")}.get(what, True)

    def call(self, what, seconds):
        if what in ("battleship", "fireworks"):
            show = getattr(self, what)
            show.call(seconds)
            if self.weather.clouds > 0.6:
                self.weather.clear_until = seconds + show.settings["called_seconds" if show is self.fireworks else "seconds"]
        elif what == "birds":
            self.birds.call(seconds)
        elif what == "man":
            self.fisherman.call(seconds)
        else:
            self.life.call({"fish": "jump"}.get(what, what), seconds)

    def render(self, hour, day, seconds=0.0, mouse=None):
        picture = self.picture(hour, day, seconds, mouse)
        weather = self.weather
        palette = self.lighting.palette(hour, self.year.at(day), seconds, weather.overcast, weather.raining,
                                        weather.snowing, weather.thunder,
                                        self.lightning.glow(seconds, weather.thunder),
                                        self.battleship.greeting(seconds))
        return palette.take(picture)

    def picture(self, hour, day, seconds=0.0, mouse=None):
        season = self.year.at(day)
        date, clock = self.clock or (season.day // 1, hour % 24)
        self.weather.advance(date, clock, season, seconds)
        self.battleship.advance(seconds, int(date), hour % 24, season, self.weather.clouds < 0.6)
        rise, set_ = season.sun_hours
        self.dark = not rise - 0.8 < hour % 24 < set_ + 0.8
        self.fireworks.advance(seconds, int(date), clock, self.year.celebrating != "off", self.dark)
        trees = self._trees(hour, season, seconds)
        whole = np.vstack([self._last_top, trees])
        picture = whole[self.view_up:]
        mouse = mouse and (mouse[0], mouse[1] - self.view_up)
        self.fireworks.paint(whole, seconds)
        self.battleship.paint(picture, seconds)
        self.floating.paint(picture, seconds, self._place.behind)
        self.lightning.paint(picture, seconds, self.weather.thunder, self._place)
        is_day, rain = self._is_day(hour, season), self.weather.raining
        self.fisherman.advance(seconds, hour % 24, season, self._starry(season), rain, self.weather.snowing,
                               self.battleship.middle(seconds), self.fireworks.seen_at())
        if self.life.busy(seconds):
            self.life.paint(picture, seconds, mouse, self.fisherman.seen_at())
        self.smoke.paint(picture, seconds, season, is_day, self.lighting.sun_progress(hour % 24, season),
                         self.weather.wind, rain)
        dry = rain + self.weather.snowing < 0.1
        self.birds.paint(picture, self.birds.flying(seconds, season, is_day and dry), seconds, season,
                         self._place.treetops)
        self.fisherman.paint(picture, seconds, season,
                             lambda x, y, age: self.life.rings(picture, x, y, age, 0.6))
        self.rain.paint(picture, whole, seconds, rain, self.weather.wind)
        self.snowfall.paint(whole, seconds, self.weather.snowing, self.weather.wind)
        return whole[:self.height]

    def _trees(self, hour, season, seconds):
        water, weather = self._water(hour, season, seconds), self.weather
        key = int(seconds * weather.settings["trees"]["steps"]), self._stage
        if key != self._last_sway_key:
            self._last_sway_key, self._last_swayed = key, None
            self._last_sway = self._place.swaying.sources(weather.wind, weather.gusts, seconds)
        if self._last_swayed is None:
            pixels, sources = self._last_sway
            self._last_swayed = water.copy()
            self._last_swayed.ravel()[pixels] = water.ravel()[sources]
        return self._last_swayed

    def _water(self, hour, season, seconds):
        still, mirrored = self._still(hour, season)
        place = self._place
        steps, river_steps = self.data["water"]["steps"], self.data["river"]["steps"]
        lake_key = (self._last_key, int(seconds * steps))
        river_key = (lake_key, int(seconds * river_steps))
        if lake_key != self._last_lake_key:
            sun = self._sun_position(hour, season) if self._is_day(hour, season) else None
            if sun and self._last_clouds[min(sun[1] + EXTRA, len(self._last_clouds) - 1), sun[0]]:
                sun = None
            self._last_lake_key, self._last_water, self._last_swayed = lake_key, still.copy(), None
            mirrored = self.fireworks.reflect(self.battleship.reflect(mirrored, place.lake, seconds), place.lake, seconds)
            place.lake.paint(self._last_water, mirrored, sun, lake_key[1] / steps, season.flow,
                             max(self.weather.wind, 0.7 * self.weather.raining))
            place.leaves.paint(self._last_water, lake_key[1] / steps, self.life.seed, season.fallen)
        if river_key != self._last_river_key:
            self._last_river_key, self._last_swayed = river_key, None
            place.river.paint(self._last_water, still, river_key[1] / river_steps)
        return self._last_water

    def _still(self, hour, season):
        key = (season.day, self._sun_position(hour, season), self._night_progress(hour, season),
               self._day_progress(hour, season), self._moon_angle(hour),
               (int(self.weather.drift), round(self.weather.clouds * 40) / 40, round(self.weather.overcast * 25) / 25))
        if key != self._last_key:
            self._last_key, self._last_still = key, self._compose(season, *key[1:])
        return self._last_still

    def _is_day(self, hour, season):
        return 0 < self.lighting.sun_progress(hour % 24, season) < 1

    def _starry(self, season):
        if self.weather.forced or self.clock:
            return self.weather.clouds < 0.5
        late = season.sun_hours[1] + 2
        return self.weather.forecast("clouds", season.day // 1, late, season) < 0.5

    def _night_progress(self, hour, season):
        rise, set_ = season.sun_hours
        if rise <= hour % 24 < set_:
            return None
        return round(((hour - set_) % 24) / (24 - set_ + rise) * 400) / 400

    def _day_progress(self, hour, season):
        return round(clamp(self.lighting.sun_progress(hour % 24, season)) * 200) / 200

    def _moon_angle(self, hour):
        angle = round(Moon.angle_at(self.data, hour % 24) * 400) / 400
        return angle if abs(angle) < 1.3 else None

    def _moon(self, *key):
        if key != self._last_moon[0]:
            angle, sun, night, day = key
            path, turn = self.data["sun_path"], day - 0.5
            if night is not None:
                turn = night + 0.5
                sun = (path["set_x"] + (path["rise_x"] - path["set_x"]) * night,
                       path["horizon_y"] + path["height"] * math.sin(math.pi * night))
            self._last_moon = key, Moon(self.data, self.slots, self.sky, angle, math.pi * turn, sun)
        return self._last_moon[1]

    def _sun_position(self, hour, season):
        path = self.data["sun_path"]
        progress = clamp(self.lighting.sun_progress(hour, season), -0.12, 1.12)
        return (round(path["rise_x"] + (path["set_x"] - path["rise_x"]) * progress),
                round(path["horizon_y"] - path["height"] * math.sin(math.pi * progress)))

    def _shade(self, season, day):
        key = self._stage, round(season.daylight, 2), day
        last = self._last_shade_key
        if self.unhurried and last and last[0] == key[0] and abs(last[2] - day) < self.shadows_wait:
            return self._last_shade
        if key != last:
            path = self.data["sun_path"]
            sun_x = path["rise_x"] + (path["set_x"] - path["rise_x"]) * day
            self._last_shade_key = key
            self._last_shade = [mask * SHADED * self.slots.count
                                for mask in self._place.shadows.cast(sun_x, day, season.daylight)]
        return self._last_shade

    def _shades(self, season, night, day, clouds):
        shades = self._shade(season, day)
        if night is None:
            passing = self.cloud_shadows.cast(self._place.rows, *clouds) * SHADED * self.slots.count
            shades = [np.maximum(shade, passing) for shade in shades]
        return shades

    def _compose(self, season, sun, night, day, moon, clouds):
        layer, objects = self._dress(season)
        shades = Preparation(lambda: self._shades(season, night, day, clouds))
        self._last_clouds = self.clouds.look(*clouds)
        sky = self.sky.paint(sun, night, None if moon is None else self._moon(moon, sun, night, day),
                             self._last_clouds)
        self._last_top = sky[EXTRA - self.view_up:EXTRA].copy()
        self._last_top[:, self.data["elevator"]["x"]] = [
            self.slots[f"elevator:{elevator_step(self.data, y)}"] for y in range(-self.view_up, 0)]
        land_shade, object_shade = shades.wait()
        picture, high = layer + land_shade, len(sky) - EXTRA
        picture[:high] = np.where(layer[:high] == EMPTY, sky[EXTRA:], picture[:high])
        mirrored = self._place.lake.mirror(picture, sky)
        return np.where(objects == EMPTY, picture, objects + object_shade), mirrored

    def _dress(self, season):
        if self._world is None:
            self._world = self._paint()
        if season.stage == self._stage:
            self._coming = None
        elif self._place_ready(season.stage):
            self._stage, self._place = self._coming.stage, self._coming.result
            self._coming, self._dressed = None, {}
            self.life.settle(self._place.lake.visible & ~self.fisherman.outline())
            self.rain.settle(self._place.lake.visible, self._place.objects != EMPTY)
        self.behind = season.stage != self._stage
        place = self._place
        snowlines = [season.mix(mountain["snowline"]) for mountain in self.data["mountains"]]
        return (self._covered("layer", place.snow, place.layer, season.snow, snowlines),
                self._covered("objects", place.home.snow, place.objects, season.snow, []))

    def _covered(self, name, snow, layer, valley, snowlines):
        return self._keep(self._dressed, name, (valley, *snowlines), lambda: snow.cover(layer, self.slots, valley, snowlines))

    @staticmethod
    def _keep(kept, name, key, make):
        found = kept.get(name)
        if found is None or found[0] != key:
            found = kept[name] = key, make()
        return found[1]

    def _place_ready(self, stage):
        wait = not self.unhurried or self._place is None
        if self._coming is None or wait and self._coming.stage != stage:
            self._coming = self._prepare_place(stage)
            self._coming.stage = stage
        if wait:
            self._coming.wait()
        return self._coming.finished()

    def _prepare_place(self, stage):
        return Steps(self._arrange(*stage))

    def _paint_valley(self):
        leafy, bare = (Landscape(self.width, self.height, self.slots) for _ in range(2))
        snow = SnowMap(self.width, self.height)
        for number, mountain in enumerate(self.data["mountains"]):
            paint_mountain(leafy, mountain, number + 1, snow, self.data["horizon"] + 33)
            if number == 0:
                paint_city(leafy, self.data)
        bare.layer[:] = leafy.layer
        return leafy, bare, snow, paint_land(leafy, bare, self.land)

    def _paint(self):
        leafy, bare, snow, tops = self._paint_valley()
        can_drop = np.array([drops_leaves(*(tree[n] for n in (4, 3, 6))) for tree in self.land.trees()] + [False])
        luck = hash01(np.where(can_drop[leafy.owner], leafy.owner, bare.owner), 0, 192)

        return SimpleNamespace(leafy=leafy, bare=bare, luck=luck, snow=snow,
                               homes=[self._paint_home(leafy, tops.copy(), festive) for festive in (False, True)])

    def _paint_home(self, leafy, tops, festive):
        in_front, group = Landscape(self.width, self.height, self.slots), self.data["homestead"]
        in_front.place(group["x"], group["y"], mirrored=group["facing"] == "left")
        if festive:
            paint_tree_glow(in_front, group["tree"])
        paint_path(in_front, group["cabin"])
        paint_dock(in_front, group["dock"], self._on_screen(leafy, self.land.lake_at(1)))
        self._lay_flat(in_front)
        before = in_front.layer.copy()
        paint_cabin(in_front, group["cabin"], festive)
        self._stand_up(in_front, in_front.layer != before, tops)
        before = in_front.layer.copy()
        paint_woodpile(in_front, group["woodpile"])
        self._stand_up(in_front, in_front.layer != before, tops)
        if festive:
            before = in_front.layer.copy()
            paint_christmas_tree(in_front, group["tree"])
            self._stand_up(in_front, in_front.layer != before, tops, group["y"] + group["tree"]["y"])
        paint_boat(in_front, group["boat"])
        snow = SnowMap(self.width, self.height, patch=4)
        snow.in_valley(in_front.layer != EMPTY, self.data["clearing"]["height"])
        return SimpleNamespace(in_front=in_front, tops=tops, snow=snow)

    def _arrange(self, leaves, level, ice, flow, festive):
        world, land, home, kept = self._world, self.land, self._world.homes[festive], self._kept
        materials, ice_cover = self._keep(kept, "ground", (level, ice, flow), lambda: land.ground_slots(
            self.slots, level, ice * self.data["lake"]["ice"], flow))
        yield
        dropped = world.luck >= leaves
        layer, depth, shadows_on = (np.where(dropped, getattr(world.bare, name), getattr(world.leafy, name))
                                    for name in ("layer", "depth", "ground"))
        scene = SimpleNamespace(layer=layer, depth=depth, thickness=world.leafy.thickness,
                                width=self.width, height=self.height)
        ground = materials[world.leafy.ground_z, np.arange(self.width)]
        for shadows in (2, 3):
            ground = np.where(shadows_on >= shadows, self.slots.darker[ground], ground)
        layer[shadows_on > 0] = ground[shadows_on > 0]
        yield
        snow = world.snow.with_valley(depth >= 0, land.heights[depth, np.arange(self.width)])
        is_water = self._on_screen(world.leafy, land.lake_at(level))
        is_river = self._on_screen(world.leafy, land.river_at(flow, level)) & (shadows_on == 1)
        river = River(self.data["river"], self.slots, land, is_river, depth)
        river.paint(layer, layer, 0)
        yield
        mirror = self._keep(kept, "mirror", level, lambda: Mirror(self.data, is_water, layer == EMPTY))
        yield
        objects = home.in_front.layer
        objects = np.where((objects >= self.slots.count) & ~is_water, EMPTY, objects)
        visible = is_water & (shadows_on > 0) & (objects == EMPTY) & ~self._on_screen(world.leafy, ice_cover)
        mouth = land.mouth_at(level)
        lake = self._keep(kept, "lake", (level, visible.tobytes()), lambda: Lake(
            self.data, self.slots, mirror, is_water, visible, mouth))
        yield
        leaves = Leaves(self.data["leaves"], self.slots, visible, mouth, self.data["ground_top"])
        shadows = Shadows(self.lighting.data["shadows"], self.data["ground_top"], home.tops, (scene, home.in_front))
        rows = np.where(home.in_front.depth >= 0, home.in_front.depth, depth)
        yield
        owner = np.where(dropped, world.bare.owner, world.leafy.owner)
        swaying = Swaying(self.weather.settings, land.trees(), owner, depth, objects == EMPTY, self._feet())
        yield
        return SimpleNamespace(home=home, snow=snow, layer=layer, objects=objects, lake=lake, river=river, leaves=leaves,
                               shadows=shadows, rows=rows, swaying=swaying, open_sky=(layer == EMPTY) & (objects == EMPTY),
                               behind=(depth < 0) & (objects == EMPTY),
                               treetops=Treetops(land, scene, home.in_front))

    def _feet(self):
        rows = self.land.rows
        return self._keep(self._kept, "feet", None, lambda: np.array(
            [rows[tree[0], clamp(tree[2], 0, self.width - 1)] + tree[1] for tree in self.land.trees()]))

    def _on_screen(self, canvas, points):
        return points[canvas.ground_z, np.arange(self.width)] & (canvas.ground_z >= 0)

    def _lay_flat(self, canvas):
        rows, cols = np.nonzero((canvas.layer != EMPTY) & (canvas.layer < self.slots.count))
        canvas.depth[rows, cols] = rows - self.data["ground_top"] + self.data["clearing"]["height"]

    def _stand_up(self, canvas, pixels, tops, foot=None):
        ground, feet = self.data["clearing"]["height"], []
        for x in np.nonzero(pixels.any(axis=0))[0]:
            rows = np.nonzero(pixels[:, x])[0]
            bottom = foot or rows.max()
            z = bottom - self.data["ground_top"] + ground
            canvas.depth[rows, x] = z
            walls = tops[z - 3:z + 1, x]
            walls[:] = np.maximum(walls, ground + bottom - rows.min())
            feet.append(z)
        canvas.thickness[pixels] = max(feet) - min(feet) + 4
