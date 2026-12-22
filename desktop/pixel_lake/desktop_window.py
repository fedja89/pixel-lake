import os

os.environ.update(SDL_VIDEODRIVER="x11", SDL_X11_WINDOW_TYPE="_NET_WM_WINDOW_TYPE_DESKTOP",
                  SDL_VIDEO_X11_WMCLASS="pixel-lake", SDL_VIDEO_X11_NET_WM_BYPASS_COMPOSITOR="0",
                  SDL_FRAMEBUFFER_ACCELERATION="0", PYGAME_HIDE_SUPPORT_PROMPT="1")

import numpy as np
import pygame
from pygame._sdl2.video import Window
from Xlib import X, Xatom, Xutil, display, error
from Xlib.ext import shape

from .screen import show

EVERY_DESKTOP, SOLID, STEP = 0xFFFFFFFF, 0xFFFFFFFF, 8
ICONS = "nemo-desktop"
GONE = error.BadWindow, error.BadDrawable


class DesktopWindow:
    def __init__(self, picture_size):
        pygame.display.init()
        pygame.display.set_allow_screensaver(True)
        self.canvas = pygame.Surface(picture_size, 0, 32)
        self.size = pygame.display.get_desktop_sizes()[0]
        self.screen = pygame.display.set_mode(self.size, pygame.NOFRAME | pygame.HIDDEN)
        pygame.display.set_caption("Pixel Lake")
        self.sdl_window, self.visible = Window.from_display_module(), False
        self.x = display.Display()
        self.root = self.x.screen().root
        self.id = pygame.display.get_wm_info()["window"]
        self.window = self.x.create_resource_object("window", self.id)
        self._configure()
        self._fit()

    def _atom(self, name):
        return self.x.intern_atom(name)

    def _property(self, window, name):
        found = window.get_full_property(self._atom(name), X.AnyPropertyType)
        return list(found.value) if found else []

    def _configure(self):
        self.window.set_wm_class("pixel-lake", "pixel-lake")
        self.window.change_property(self._atom("_NET_WM_WINDOW_TYPE"), Xatom.ATOM, 32,
                                    [self._atom("_NET_WM_WINDOW_TYPE_DESKTOP")])
        self.window.change_property(self._atom("_NET_WM_STATE"), Xatom.ATOM, 32,
                                    [self._atom(f"_NET_WM_STATE_{state}")
                                     for state in ("BELOW", "STICKY", "SKIP_TASKBAR", "SKIP_PAGER")])
        self.window.set_wm_hints(flags=Xutil.InputHint, input=0)
        self.window.shape_rectangles(shape.SO.Set, shape.SK.Input, X.Unsorted, 0, 0, [])
        self.x.sync()

    def _fit(self):
        (width, height), (wide, high) = self.size, self.canvas.get_size()
        self.scale = max(min(width // wide, height // high), 1)
        place = pygame.Rect(0, 0, wide * self.scale, high * self.scale)
        place.center = width // 2, height // 2
        self.corner = place.topleft
        self.screen.fill(0)
        self.picture = self.screen.subsurface(place.clip(self.screen.get_rect()))

    def draw(self, frame):
        pygame.event.pump()
        show(self.canvas, frame, self.picture)
        pygame.display.flip()
        if not self.visible:
            self.visible = True
            self.sdl_window.show()
            pygame.event.pump()
            self._lower()
            pygame.display.flip()

    def mouse(self):
        pointer = self.root.query_pointer()
        return (pointer.root_x - self.corner[0]) // self.scale, (pointer.root_y - self.corner[1]) // self.scale

    def covered(self):
        if self._property(self.root, "_NET_SHOWING_DESKTOP") == [1]:
            return False
        desktop = (self._property(self.root, "_NET_CURRENT_DESKTOP") or [0])[0]
        areas = self._property(self.root, "_NET_WORKAREA")
        x, y, width, height = areas[4 * desktop:4 * desktop + 4] or (0, 0, *self.size)
        open_spots = np.ones((height // STEP, width // STEP), bool)
        for left, top, right, bottom in self._windows(desktop):
            rows, cols = (slice(*(max(round((edge - start) / STEP), 0) for edge in edges))
                          for start, edges in ((y, (top, bottom)), (x, (left, right))))
            open_spots[rows, cols] = False
        return not open_spots.any()

    def _windows(self, desktop):
        unseen = self._atom("_NET_WM_STATE_HIDDEN")
        for number in self._property(self.root, "_NET_CLIENT_LIST_STACKING"):
            window = self.x.create_resource_object("window", number)
            try:
                if (self._atom("_NET_WM_WINDOW_TYPE_DESKTOP") in self._property(window, "_NET_WM_WINDOW_TYPE")
                        or unseen in self._property(window, "_NET_WM_STATE")
                        or self._property(window, "_NET_WM_DESKTOP") not in ([desktop], [EVERY_DESKTOP], [])
                        or self._property(window, "_NET_WM_WINDOW_OPACITY") not in ([SOLID], [])):
                    continue
                size, corner = window.get_geometry(), window.translate_coords(self.root, 0, 0)
                frame = self._property(window, "_NET_FRAME_EXTENTS") or [0] * 4
                shadow = self._property(window, "_GTK_FRAME_EXTENTS") or [0] * 4
            except GONE:
                continue
            left, right, top, bottom = (a - b for a, b in zip(frame, shadow))
            yield -corner.x - left, -corner.y - top, size.width - corner.x + right, size.height - corner.y + bottom

    def check(self):
        pygame.event.pump()
        size = pygame.display.get_desktop_sizes()[0]
        changed = size != self.size
        if changed:
            self.size = size
            self.screen = pygame.display.set_mode(size, pygame.NOFRAME)
            self.window.configure(x=0, y=0)
            self._fit()
            self._lower()
        if self._above_icons():
            self._lower()
        return changed

    def _lower(self):
        self.window.configure(stack_mode=X.Below)
        self.x.sync()

    def _programs(self):
        for number in self._property(self.root, "_NET_CLIENT_LIST_STACKING"):
            try:
                name = self.x.create_resource_object("window", number).get_wm_class()
            except GONE:
                continue
            yield number, name and name[0]

    def icons_ready(self):
        return any(name == ICONS for _, name in self._programs())

    def _above_icons(self):
        for number, name in self._programs():
            if number == self.id or name == ICONS:
                return name == ICONS
        return False
