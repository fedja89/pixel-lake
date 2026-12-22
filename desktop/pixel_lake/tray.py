from pathlib import Path

import gi

gi.require_version("Gtk", "3.0")
gi.require_version("XApp", "1.0")
from gi.repository import Gtk, XApp

from . import autostart
from .settings import CHOICES

ICON = Path(__file__).with_name("icon.svg")
CALLS = {"battleship": "Battleship", "visitor": "Lake visitor", "birds": "Birds", "fish": "Fish",
         "fireworks": "Fireworks", "man": "Fisherman"}


class Tray:
    def __init__(self, wallpaper):
        self.wallpaper = wallpaper
        self.menu, self.row = Gtk.Menu(), 0
        self.pause = self._add(Gtk.MenuItem(), wallpaper.toggle_pause)
        self._line()
        for column, (group, choices) in enumerate(CHOICES.items()):
            self._column(column, group.capitalize(), self._choices(group, choices))
        self.calls = {what: self._acting(Gtk.MenuItem(label=label), lambda what=what: wallpaper.call(what))
                      for what, label in CALLS.items()}
        self._column(len(CHOICES), "Call", self.calls.values())
        self.row += 1 + max(map(len, (*CHOICES.values(), CALLS)))
        self._line()
        smooth = Gtk.CheckMenuItem(label="Smooth transition", active=wallpaper.settings.smooth)
        self._add(smooth, lambda: wallpaper.settings.choose_smooth(smooth.get_active()))
        self.at_login = self._add(Gtk.CheckMenuItem(label="Start at login"), self._switch_login)
        self._add(Gtk.MenuItem(label="Quit"), wallpaper.quit)
        self.menu.show_all()
        self.menu.connect("show", self.refresh)
        self.icon = XApp.StatusIcon()
        self.icon.set_name("pixel-lake")
        self.icon.set_icon_name(str(ICON))
        self.icon.set_primary_menu(self.menu)
        self.icon.set_secondary_menu(self.menu)
        self.refresh()

    def refresh(self, *_):
        paused = self.wallpaper.paused
        self.pause.set_label("Continue" if paused else "Pause")
        self.icon.set_tooltip_text("Pixel Lake (paused)" if paused else "Pixel Lake")
        self.at_login.set_sensitive(autostart.available())
        self.at_login.set_active(autostart.enabled())
        scene = None if paused else self.wallpaper.scene
        for item in self.calls.values():
            item.set_sensitive(scene is not None)
        self.calls["fireworks"].set_sensitive(scene is not None and scene.dark)
        self.calls["man"].set_sensitive(scene is not None and scene.fisherman.place in ("dock", "lawn"))

    def _switch_login(self):
        if self.at_login.get_active() != autostart.enabled():
            autostart.switch(self.at_login.get_active())

    @staticmethod
    def _acting(item, action):
        item.connect("activate", lambda _: action())
        return item

    def _add(self, item, action):
        self._across(self._acting(item, action))
        return item

    def _line(self):
        self._across(Gtk.SeparatorMenuItem())

    def _across(self, item):
        self.menu.attach(item, 0, len(CHOICES) + 1, self.row, self.row + 1)
        self.row += 1

    def _column(self, column, title, items):
        heading = Gtk.MenuItem(label=title, sensitive=False)
        heading.get_child().set_markup(f"<b>{title}</b>")
        for row, item in enumerate((heading, *items), self.row):
            self.menu.attach(item, column, column + 1, row, row + 1)

    def _choices(self, group, choices):
        items = []
        for choice, label in choices.items():
            item = Gtk.RadioMenuItem.new_with_label_from_widget(items[0] if items else None, label)
            item.set_active(choice == self.wallpaper.settings.chosen[group])
            item.connect("toggled", self._chosen, group, choice)
            items.append(item)
        return items

    def _chosen(self, item, group, choice):
        if item.get_active():
            self.wallpaper.choose(group, choice)
