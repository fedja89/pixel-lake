import io
import json
import pickle
import sys
import time
from pathlib import Path

import numpy as np

sys.path[:0] = ["/lake", "/lake/desktop"]

import valley
from pixel_lake import tools

STEP_SECONDS, SHADOWS_WAIT, PATIENCE_SECONDS = 0.012, 0.03, 3
VALLEY = Path("/lake/valley.npz")


class Preparation:
    def __init__(self, prepare):
        self.result = prepare()

    def finished(self):
        return True

    def wait(self):
        return self.result


class Steps:
    def __init__(self, steps):
        self.steps, self.result = steps, None

    def finished(self):
        until = time.perf_counter() + STEP_SECONDS
        while self.steps and time.perf_counter() < until:
            try:
                next(self.steps)
            except StopIteration as end:
                self.steps, self.result = None, end.value
        return not self.steps

    def wait(self):
        while not self.finished():
            pass
        return self.result


tools.Preparation, tools.Steps = Preparation, Steps

from pixel_lake.canvas import Landscape
from pixel_lake.choices import CALLS, CHOICES
from pixel_lake.director import Director
from pixel_lake.scene import Scene
from pixel_lake.snow import SnowMap
from pixel_lake.sun import place_of_zone


def wake_scene():
    scene = Scene()
    if VALLEY.exists():
        scene._paint_valley = lambda: valley.unpack(scene, VALLEY, Landscape, SnowMap)
    scene._world = scene._paint()
    return scene


def shared(scene):
    found = {"slots": scene.slots, "data": scene.data, "uneven": scene._world.snow.uneven}
    for number, home in enumerate(scene._world.homes):
        found |= {f"home{number}": home, f"front{number}": home.in_front, f"snow{number}": home.snow}
    return found


class Helper:
    def __init__(self):
        self.scene = wake_scene()
        self.names = {id(thing): name for name, thing in shared(self.scene).items()}

    def arrange(self, stage):
        file = io.BytesIO()
        pickler = pickle.Pickler(file, 5)
        pickler.persistent_id = lambda thing: self.names.get(id(thing))
        pickler.dump(tools.finish(self.scene._arrange(*json.loads(stage))))
        return file.getbuffer()


class Order:
    def __init__(self, scene, stage):
        self.scene, self.stage, self.result = scene, stage, None
        self.until = time.monotonic() + PATIENCE_SECONDS

    def finished(self):
        return self.result is not None or time.monotonic() > self.until and self.wait() is not None

    def wait(self):
        if not self.result:
            self.result = tools.finish(self.scene._arrange(*self.stage))
        return self.result


class Page:
    def __init__(self, zone):
        self.director = Director({group: next(iter(choices)) for group, choices in CHOICES.items()}, place_of_zone(zone))
        self.scene, self.mouse = wake_scene(), None
        self.scene.shadows_wait = SHADOWS_WAIT
        self.scene.reseed(int(time.time()))
        self.order, self.things = None, shared(self.scene)

    def use_helper(self, ask):
        def prepare(stage):
            self.order = Order(self.scene, stage)
            if self.scene.unhurried:
                ask(json.dumps(stage))
            return self.order

        self.scene._prepare_place = prepare

    def deliver(self, stage, parcel):
        if self.order and not self.order.result and json.dumps(self.order.stage) == stage:
            unpickler = pickle.Unpickler(io.BytesIO(parcel.to_py()))
            unpickler.persistent_load = self.things.get
            self.order.result = unpickler.load()

    def picture(self, seconds):
        frame = self.director.render(self.scene, seconds, self.mouse).astype(np.uint32)
        return 0xFF000000 | (frame & 0xFF) << 16 | frame & 0xFF00 | frame >> 16

    def state(self):
        hour, day = self.director.shown
        return [hour, day, self.travels(), *(self.scene.can(what) for what in CALLS)]

    def choose(self, group, choice, smooth, seconds):
        self.director.chosen[group] = choice
        self.director.transition = None
        self.scene.unhurried = isinstance(choice, (int, float))
        if smooth:
            self.director.travel(self.scene, seconds)

    def travels(self):
        return self.director.transition is not None

    def point(self, x, y):
        self.mouse = None if x is None else (x, y)

    def call(self, what, seconds):
        self.scene.call(what, seconds)

    def skip_ahead(self):
        self.director.transition = None
        self.scene.weather.skip_ahead()
