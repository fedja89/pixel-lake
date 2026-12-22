import json
import os
from pathlib import Path

from gi.repository import GLib

CONFIG = Path(GLib.get_user_config_dir())
FILE = CONFIG / "pixel-lake" / "settings.json"
ABOUT = ("Written by the tray menu. latitude and longitude: your own place, for example 51.48 and 0.0, read at the "
         "start. null: the place of the system time zone.")
CHOICES = {
    "season": {"calendar": "By the calendar", "winter": "Winter", "spring": "Spring", "summer": "Summer",
               "autumn": "Autumn"},
    "time": {"real": "Real time", "dawn": "Dawn", "day": "Day", "evening": "Evening", "night": "Night"},
    "weather": {"natural": "Natural", "clear": "Clear", "cloudy": "Cloudy", "windy": "Windy", "overcast": "Overcast",
                "rain": "Rain or snow", "storm": "Storm"},
    "holidays": {"calendar": "By the calendar", "always": "Always", "off": "Off"}}


def _degrees(value, limit):
    return value if type(value) in (int, float) and -limit <= value <= limit else None


def write_file(file, text):
    unfinished = file.with_name(file.name + ".new")
    try:
        file.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
        with open(unfinished, "w", encoding="utf-8") as output:
            output.write(text)
            output.flush()
            os.fsync(output.fileno())
        unfinished.replace(file)
    except OSError as problem:
        print(f"{file} could not be saved: {problem}", flush=True)


class Settings:
    def __init__(self, file=FILE):
        self.file = file
        found = self._read()
        self.chosen = {group: found.get(group) if found.get(group) in list(choices) else next(iter(choices))
                       for group, choices in CHOICES.items()}
        self.smooth = found.get("smooth") is not False
        self.latitude, self.longitude = _degrees(found.get("latitude"), 90), _degrees(found.get("longitude"), 180)

    @property
    def place(self):
        return None if None in (self.latitude, self.longitude) else (self.latitude, self.longitude)

    def choose(self, group, choice):
        self.chosen[group] = choice
        self.save()

    def choose_smooth(self, smooth):
        self.smooth = smooth
        self.save()

    def save(self):
        data = {"_about": ABOUT, **self.chosen, "smooth": self.smooth, "latitude": self.latitude,
                "longitude": self.longitude}
        write_file(self.file, json.dumps(data, indent=2) + "\n")

    def _read(self):
        try:
            found = json.loads(self.file.read_text(encoding="utf-8"))
        except FileNotFoundError:
            return {}
        except (OSError, ValueError, RecursionError) as problem:
            print(f"The settings could not be read, using the defaults: {problem}", flush=True)
            return {}
        return found if isinstance(found, dict) else {}
