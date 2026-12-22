#!/usr/bin/env python3
import argparse
import datetime
import faulthandler
import os
import time

os.environ.setdefault("PYGAME_HIDE_SUPPORT_PROMPT", "1")

import pygame

from pixel_lake.scene import Scene, load
from pixel_lake.screen import show
from pixel_lake.seasons import SEASONS, YEAR, day_number
from pixel_lake.sun import now
from pixel_lake.tools import Preparation, clamp
from pixel_lake.wormhole import Wormhole

KEYS = """keys:
       Space play/pause    Left/Right 10 minutes    Up/Down speed
       S next season       N back to now            H hide controls    Esc quit
       Y play the year     Page Up/Down one week
       W other weather     (clear, cloudy, windy, overcast, rain or snow, storm, then natural)
       F a fish jumps      A the visitor comes up      B birds take off
       M the man does something, each time another thing
       U the battleship passes
       X fireworks, only in the dark
       (all of these also happen by themselves, rarely)"""
CALLS = {pygame.K_f: "fish", pygame.K_a: "visitor", pygame.K_b: "birds", pygame.K_m: "man", pygame.K_u: "battleship",
         pygame.K_x: "fireworks"}
FPS, FLIGHT_FPS = 12, 30
BAR_HEIGHT = 108
DAYS_PER_SECOND = 6
SPEEDS = [("1x", 1 / 3600), ("10 min/s", 1 / 6), ("1 h/s", 1.0), ("3 h/s", 3.0)]
BACKGROUND, PANEL, ACTIVE = (18, 22, 34), (44, 52, 74), (86, 168, 190)
TEXT, MUTED = (226, 232, 240), (140, 150, 170)
YEAR_COLORS = {"winter": (120, 100, 80), "spring": (143, 192, 76), "summer": (58, 118, 60), "autumn": (201, 118, 44)}


class Preview:
    def __init__(self, scene, scale, hour, day, wormhole=None, flown=0.0):
        self.scene, self.scale = scene, scale
        self.wormhole, self.flown = wormhole, flown
        self.hour, self.day = hour, float(day)
        self.speed, self.playing, self.show_bar = 0, True, True
        self.year_plays, self.dragging = False, None
        self.seconds = 0.0
        self.picture_size = (scene.width * scale, scene.height * scale)
        self.canvas = pygame.Surface((scene.width, scene.height), 0, 32)
        self.font = pygame.font.Font(None, 22)
        self.buttons = []
        self.strips = {}
        self._open_window()

    def _open_window(self):
        width, height = self.picture_size
        self.screen = pygame.display.set_mode((width, height + (BAR_HEIGHT if self.show_bar else 0)))
        pygame.display.set_caption("Pixel Lake preview")
        self._place_controls()

    def _place_controls(self):
        width, top = self.picture_size
        self.slider = pygame.Rect(20, top + 14, width - 40, 14)
        self.year_slider = pygame.Rect(20, top + 42, width - 40, 10)
        self.buttons = []
        x, y = 20, top + 68

        def add(label, is_active, action, gap=6):
            nonlocal x
            label_width = max(self.font.size(text)[0] for text in (label() if callable(label) else label, "Pause"))
            rect = pygame.Rect(x, y, label_width + 22, 28)
            self.buttons.append((rect, label, is_active, action))
            x = rect.right + gap

        add(lambda: "Pause" if self.playing else "Play", lambda: False, self.toggle_play)
        add("Now", lambda: False, self.go_to_now, 22)
        for number, (label, _) in enumerate(SPEEDS):
            add(label, lambda n=number: self.speed == n, lambda n=number: self.set_speed(n),
                22 if number == len(SPEEDS) - 1 else 6)
        for season in SEASONS:
            add(season.capitalize(), lambda s=season: self.today().name == s, lambda s=season: self.set_season(s),
                22 if season == SEASONS[-1] else 6)
        add("Play the year", lambda: self.year_plays, self.toggle_year)
        self.status_x = x + 16

    def toggle_play(self):
        self.playing = not self.playing

    def go_to_now(self):
        hour, date = now()
        self.hour, self.day, self.speed, self.playing = hour, float(day_number(date)), 0, True
        self.year_plays = False

    def toggle_year(self):
        self.year_plays = not self.year_plays

    def set_speed(self, number):
        self.speed, self.playing = clamp(number, 0, len(SPEEDS) - 1), True

    def set_season(self, season):
        self.day, self.year_plays = float(self.scene.year.at(season).day), False

    def today(self):
        return self.scene.year.at(self.day)

    def _pass_days(self, days):
        self.day = (self.day - 1 + days) % YEAR + 1

    def _drag_to(self, x):
        way = clamp((x - self.slider.x) / self.slider.width, 0, 0.99999)
        if self.dragging is self.slider:
            self.hour = way * 24
        else:
            self.day = 1 + way * YEAR

    def handle(self, event):
        if event.type == pygame.QUIT:
            return False
        if event.type == pygame.MOUSEBUTTONDOWN and event.button == 1 and self.show_bar:
            for slider in (self.slider, self.year_slider):
                if slider.inflate(0, 14).collidepoint(event.pos):
                    self.dragging = slider
                    self._drag_to(event.pos[0])
            for rect, _, _, action in self.buttons:
                if rect.collidepoint(event.pos):
                    action()
        elif event.type == pygame.MOUSEBUTTONUP:
            self.dragging = None
        elif event.type == pygame.MOUSEMOTION and self.dragging:
            self._drag_to(event.pos[0])
        elif event.type == pygame.KEYDOWN:
            if event.key == pygame.K_ESCAPE:
                return False
            elif event.key == pygame.K_SPACE:
                self.toggle_play()
            elif event.key in (pygame.K_LEFT, pygame.K_RIGHT):
                self.hour = (self.hour + (1 if event.key == pygame.K_RIGHT else -1) / 6) % 24
            elif event.key in (pygame.K_UP, pygame.K_DOWN):
                self.set_speed(self.speed + (1 if event.key == pygame.K_UP else -1))
            elif event.key == pygame.K_s:
                self.set_season(SEASONS[(SEASONS.index(self.today().name) + 1) % len(SEASONS)])
            elif event.key == pygame.K_w:
                self.scene.weather.next_kind()
            elif event.key == pygame.K_y:
                self.toggle_year()
            elif event.key in (pygame.K_PAGEUP, pygame.K_PAGEDOWN):
                self._pass_days(7 if event.key == pygame.K_PAGEDOWN else -7)
            elif event.key == pygame.K_n:
                self.go_to_now()
            elif event.key in CALLS:
                self.scene.call(CALLS[event.key], self.seconds)
            elif event.key == pygame.K_h:
                self.show_bar = not self.show_bar
                self._open_window()
        return True

    def advance(self, elapsed):
        self.seconds += elapsed
        if self.playing and not self.dragging:
            self.hour += elapsed * SPEEDS[self.speed][1]
            self._pass_days(self.hour // 24)
            self.hour %= 24
        if self.year_plays and not self.dragging:
            self._pass_days(elapsed * DAYS_PER_SECOND)

    def mouse(self):
        if not pygame.mouse.get_focused():
            return None
        x, y = pygame.mouse.get_pos()
        return x // self.scale, y // self.scale

    def draw(self):
        frame = self.scene.render(self.hour, self.day, self.seconds, self.mouse())
        if self.wormhole:
            frame = self.wormhole.frame(self.flown + self.seconds, frame, self.seconds)
            if self.wormhole.opening(self.seconds) == 1:
                self.wormhole = None
        show(self.canvas, frame, self.screen.subsurface((0, 0, *self.picture_size)))
        if self.show_bar:
            self._draw_bar()

    def _draw_bar(self):
        width, top = self.picture_size
        self.screen.fill(BACKGROUND, (0, top, width, BAR_HEIGHT))
        self.screen.blit(self._day_strip(), self.slider)
        self.screen.blit(self._year_strip(), self.year_slider)
        for slider, way in ((self.slider, self.hour / 24), (self.year_slider, (self.day - 1) / YEAR)):
            knob = slider.x + int(way * slider.width)
            self.screen.fill(TEXT, (knob - 2, slider.y - 5, 5, slider.height + 10))
        for rect, label, is_active, _ in self.buttons:
            pygame.draw.rect(self.screen, ACTIVE if is_active() else PANEL, rect, border_radius=4)
            text = self.font.render(label() if callable(label) else label, True, TEXT)
            self.screen.blit(text, text.get_rect(center=rect.center))
        minutes = int(self.hour * 60)
        name = self.scene.lighting.light_at(self.hour, self.today())["name"]
        date = datetime.date(2001, 1, 1) + datetime.timedelta(days=int(self.day) - 1)
        clock = self.font.render(f"{date.day} {date:%B}  {minutes // 60:02}:{minutes % 60:02}  "
                                 f"{self._ship_name() or self._weather_name() or name}", True, TEXT)
        self.screen.blit(clock, (self.status_x, top + 74))
        hint = self.font.render("H hides controls", True, MUTED)
        if self.status_x + clock.get_width() + hint.get_width() + 50 < width:
            self.screen.blit(hint, (width - hint.get_width() - 20, top + 74))

    def _ship_name(self):
        place = self.scene.battleship.position(self.seconds)
        return place and f"ship from the {'left' if place[2] > 0 else 'right'}"

    def _weather_name(self):
        weather = self.scene.weather
        in_the_cold = {"rain": "snowfall", "storm": "snowstorm"} if weather.cold > 0.5 else {}
        return in_the_cold.get(weather.forced, weather.forced)

    def _day_strip(self):
        if self.strips.get("date") != self.today().day:
            strip = pygame.Surface(self.slider.size)
            for x in range(0, self.slider.width, 4):
                sky = self.scene.lighting.light_at(24 * x / self.slider.width, self.today())["sky"]
                strip.fill(sky[3], (x, 0, 4, self.slider.height))
            self.strips["date"], self.strips["day"] = self.today().day, strip
        return self.strips["day"]

    def _year_strip(self):
        if "year" not in self.strips:
            strip = pygame.Surface(self.year_slider.size)
            for x in range(0, self.year_slider.width, 4):
                season = self.scene.year.at(1 + x / self.year_slider.width * YEAR)
                color = [season.mix({name: look[n] for name, look in YEAR_COLORS.items()}) for n in range(3)]
                color = [c + (230 - c) * season.snow for c in color]
                strip.fill(color, (x, 0, 4, self.year_slider.height))
            self.strips["year"] = strip
        return self.strips["year"]

    def run(self):
        clock = pygame.time.Clock()
        while all([self.handle(event) for event in pygame.event.get()]):
            self.advance(min(clock.tick(FLIGHT_FPS if self.wormhole else FPS) / 1000, 0.5))
            self.draw()
            pygame.display.flip()


def fly(preparation, scale):
    data, clock, seconds = load("scene.json"), pygame.time.Clock(), 0.0
    width, height = data["size"]
    wormhole, canvas = Wormhole(data["wormhole"], data["size"]), pygame.Surface((width, height), 0, 32)
    screen = pygame.display.set_mode((width * scale, height * scale + BAR_HEIGHT))
    pygame.display.set_caption("Pixel Lake preview")
    picture = screen.subsurface((0, 0, width * scale, height * scale))
    while not preparation.finished():
        for event in pygame.event.get():
            if event.type == pygame.QUIT or event.type == pygame.KEYDOWN and event.key == pygame.K_ESCAPE:
                return None
        show(canvas, wormhole.frame(seconds), picture)
        pygame.display.flip()
        seconds += clock.tick(FLIGHT_FPS) / 1000
    return wormhole, seconds


def save_screenshot(scene, path, hour, day, scale):
    frame = scene.render(hour, day, 2.0)
    surface = pygame.Surface((scene.width, scene.height), 0, 32)
    pygame.surfarray.blit_array(surface, frame.T)
    pygame.image.save(pygame.transform.scale(surface, (scene.width * scale, scene.height * scale)), path)


def main():
    parser = argparse.ArgumentParser(description="Pixel Lake preview: the scene in a normal window",
                                     epilog=KEYS, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--scale", type=int, default=2, help="size of one pixel (default 2)")
    parser.add_argument("--time", type=float, help="start hour, for example 19.5 (default: now)")
    parser.add_argument("--date", type=day_number, metavar="MM-DD", help="day of the year (default: today)")
    parser.add_argument("--season", choices=SEASONS, help="a typical day of this season instead of a date")
    parser.add_argument("--screenshot", metavar="FILE", help="save one picture and exit")
    args = parser.parse_args()
    if not 1 <= args.scale <= 8:
        parser.error("--scale must be between 1 and 8")
    if args.screenshot and os.path.exists(args.screenshot):
        parser.error(f"{args.screenshot} already exists")
    faulthandler.enable()

    hour, date = now()
    if args.time is not None:
        hour = args.time % 24

    def prepare():
        scene = Scene()
        scene.reseed(int(time.time()))
        scene.begin_year(date.year)
        day = args.date or (scene.year.at(args.season).day if args.season else day_number(date))
        if not args.screenshot:
            scene.render(hour, day)
        return scene, day

    if args.screenshot:
        scene, day = prepare()
        save_screenshot(scene, args.screenshot, hour, day, args.scale)
        return
    pygame.display.init()
    pygame.display.set_allow_screensaver(True)
    pygame.font.init()
    try:
        preparation = Preparation(prepare)
        flight = fly(preparation, args.scale)
        if flight:
            scene, day = preparation.result
            Preview(scene, args.scale, hour, day, *flight).run()
    except KeyboardInterrupt:
        pass
    pygame.quit()


if __name__ == "__main__":
    main()
