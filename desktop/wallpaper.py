#!/usr/bin/env python3
import faulthandler
import signal
import sys
import time
import traceback

import gi

gi.require_version("Gtk", "3.0")
from gi.repository import Gio, GLib, Gtk

from pixel_lake.desktop_window import DesktopWindow
from pixel_lake.scene import Scene, load
from pixel_lake.seasons import day_number
from pixel_lake.settings import Settings
from pixel_lake.sun import now
from pixel_lake.tools import Preparation
from pixel_lake.transition import Transition
from pixel_lake.tray import Tray
from pixel_lake.wormhole import Wormhole

FPS, FLIGHT_FPS, TRANSITION_FPS = 12, 30, 25
CHECK_SECONDS, REFRESH_SECONDS, PATIENCE_SECONDS = 1, 60, 15
SCREENSAVER = "org.cinnamon.ScreenSaver"


class Wallpaper(Gtk.Application):
    def __init__(self):
        super().__init__(application_id="org.pixellake.Wallpaper")
        self.window, self.scene, self.status = None, None, 0
        self.timer, self.watch, self.fps = None, None, 0
        self.locked, self.covered, self.paused = False, False, False
        self.transition, self.shown = None, None
        self.seconds, self.opened, self._last = 0.0, None, time.monotonic()

    def do_activate(self):
        if self.window:
            return
        self.settings = Settings()
        if not self.settings.file.exists():
            self.settings.save()
        data = load("scene.json")
        self.wormhole = Wormhole(data["wormhole"], data["size"])
        self.window = DesktopWindow(data["size"])
        for number in (signal.SIGINT, signal.SIGTERM, signal.SIGHUP):
            GLib.unix_signal_add(GLib.PRIORITY_DEFAULT, number, self.quit)
        sys.excepthook = self.fail
        self.preparation = Preparation(self.prepare)
        if self.get_dbus_connection():
            self.get_dbus_connection().signal_subscribe(SCREENSAVER, SCREENSAVER, "ActiveChanged", None, None,
                                                        Gio.DBusSignalFlags.NONE, self.lock)
        self.hold()
        self.tray = Tray(self)
        if self.wait_for_icons():
            GLib.timeout_add(200, self.wait_for_icons)

    def wait_for_icons(self):
        if not self.window.icons_ready() and time.monotonic() - self._last < PATIENCE_SECONDS:
            return True
        if not self.watch:
            self.keep_watch()
        return False

    def fail(self, *problem):
        traceback.print_exception(*problem)
        self.status = 1
        self.quit()

    def prepare(self):
        scene = Scene()
        scene.reseed(int(time.time()))
        scene.render(*self.moment(scene))
        return scene

    def moment(self, scene):
        chosen, (hour, date) = self.settings.chosen, now()
        if date.year != scene.calendar_year:
            scene.begin_year(date.year, self.settings.place)
        weather = None if chosen["weather"] == "natural" else chosen["weather"]
        if weather != scene.weather.forced:
            scene.weather.choose(weather)
        if chosen["holidays"] != scene.year.celebrating:
            scene.year.celebrate(chosen["holidays"])
        day, season, time_of_day = day_number(date), chosen["season"], chosen["time"]
        real = (season, time_of_day) == ("calendar", "real") and not self.transition
        scene.clock = None if real else (day, hour)
        if season != "calendar":
            day = scene.year.at(season).day
        return hour if time_of_day == "real" else scene.year.at(day).hour_of(time_of_day), day

    def choose(self, group, choice):
        self.settings.choose(group, choice)
        if self.scene and not self.fps:
            self.scene.weather.skip_ahead()
            self.tick()
        elif self.shown and self.settings.smooth and group in ("season", "time"):
            self.transition = Transition(self.seconds, *self.shown, *self.moment(self.scene))
            self.set_pace()

    def call(self, what):
        self.scene.call(what, self.seconds)

    def toggle_pause(self):
        self.paused = not self.paused
        self.set_pace()
        self.tray.refresh()

    def lock(self, *signal):
        self.locked = signal[5].unpack()[0]
        if self.watch:
            GLib.source_remove(self.watch)
            self.watch = None
        if self.locked:
            self.set_pace()
        else:
            self.keep_watch()

    def keep_watch(self):
        self.check()
        self.watch = GLib.timeout_add_seconds(CHECK_SECONDS, self.check)

    def check(self):
        if self.window.check():
            self.tick()
        self.covered = self.window.covered()
        self.set_pace()
        if self.covered and not self.paused and self.scene and time.monotonic() - self._last > REFRESH_SECONDS:
            self.scene.weather.skip_ahead()
            self.tick()
        return True

    def set_pace(self):
        asleep = self.locked or self.covered or self.paused and not self.wormhole
        if asleep:
            self.transition = None
        fps = 0 if asleep else FLIGHT_FPS if self.wormhole else TRANSITION_FPS if self.transition else FPS
        if fps == self.fps:
            return
        if self.timer:
            GLib.source_remove(self.timer)
        self.timer = GLib.timeout_add(1000 // fps, self.tick) if fps else None
        was_asleep, self.fps = not self.fps, fps
        if was_asleep:
            if self.scene:
                self.scene.weather.skip_ahead()
            self.tick()

    def tick(self):
        moment = time.monotonic()
        self.seconds += min(moment - self._last, 0.5)
        self._last = moment
        if not self.scene and self.preparation.finished():
            self.scene, self.opened = self.preparation.result, self.seconds
        self.window.draw(self.look())
        return True

    def look(self):
        if not self.scene:
            return self.wormhole.frame(self.seconds)
        mouse = self.window.mouse() if self.scene.life.busy(self.seconds) else None
        self.shown = self.moment(self.scene)
        if self.transition:
            step = self.transition.at(self.seconds)
            if step:
                self.shown = step
            else:
                self.transition = None
                self.set_pace()
        self.scene.unhurried = self.transition is not None
        frame = self.scene.render(*self.shown, self.seconds, mouse)
        if self.wormhole:
            age = self.seconds - self.opened
            frame = self.wormhole.frame(self.seconds, frame, age)
            if self.wormhole.opening(age) == 1:
                self.wormhole = None
                self.set_pace()
        return frame


def main():
    faulthandler.enable()
    wallpaper = Wallpaper()
    wallpaper.register()
    if wallpaper.get_is_remote():
        print("Pixel Lake is already running.")
    else:
        print("Pixel Lake is running behind your icons. Press Ctrl+C to stop it.", flush=True)
    wallpaper.run()
    return wallpaper.status


if __name__ == "__main__":
    sys.exit(main())
