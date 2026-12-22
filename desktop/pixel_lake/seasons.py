import datetime
import math

import numpy as np

SEASONS = ("winter", "spring", "summer", "autumn")
YEAR = 365
LONGEST_DAY = 172


def day_number(date):
    month, day = map(int, date.split("-")) if isinstance(date, str) else (date.month, date.day)
    return datetime.date(2001, month, 28 if (month, day) == (2, 29) else day).timetuple().tm_yday


def _curve(points):
    points = sorted((day_number(date), value) for date, value in points)
    days = [day + shift for shift in (-YEAR, 0, YEAR) for day, _ in points]
    return np.array(days, float), np.array([value for _, value in points] * 3, float)


class Year:
    def __init__(self, data, sun_hours):
        self.data, self.sun_hours, self.sun_table = data, sun_hours, None
        self.curves = {name: _curve(points) for name, points in data["curves"].items()}
        self.shares = []
        for season in SEASONS:
            points = [(date, float(name == season)) for name, dates in data["calendar"].items() for date in dates]
            self.shares.append(_curve(points))
        self.holidays, self.celebrating = [day_number(date) for date in data["holidays"]], "calendar"
        self._last = None

    def follow_sun(self, table):
        self.sun_table, self._last = table, None

    def celebrate(self, when):
        self.celebrating, self._last = when, None

    def at(self, day):
        if isinstance(day, str):
            day = day_number(self.data["typical"][day])
        day = round((day - 1) % YEAR * 2) / 2 % YEAR + 1
        if self._last is None or self._last.day != day:
            self._last = Season(self, day)
        return self._last


class Season:
    def __init__(self, year, day):
        self.day, self._year = day, year
        for name, curve in year.curves.items():
            setattr(self, name, float(np.interp(day, *curve)))
        self.name = SEASONS[int(np.argmax(self.shares(day)))]
        self.clothes = year.data["clothes"][-1][1]
        for date, clothes in year.data["clothes"]:
            if day >= day_number(date):
                self.clothes = clothes
        self.daylight = (1 + math.cos(2 * math.pi * (day - LONGEST_DAY) / YEAR)) / 2
        if year.sun_table:
            self.sun_hours = year.sun_table[int(day) - 1]
        else:
            self.sun_hours = tuple(a + (b - a) * self.daylight
                                   for a, b in zip(year.sun_hours["shortest"], year.sun_hours["longest"]))
        first, last = year.holidays
        in_time = day >= first or day < last + 1
        self.festive = year.celebrating == "always" or year.celebrating == "calendar" and in_time
        self.stage = (round(self.leaves * 12) / 12, round(self.lake_level, 2), round(self.ice * 8) / 8,
                      round(self.flow * 20) / 20, self.festive)

    def hour_of(self, part):
        rise, set_ = self.sun_hours
        return {"dawn": rise + 0.5, "day": (rise + set_) / 2, "evening": set_ - 0.5, "night": (set_ + 3) % 24}[part]

    def shares(self, days):
        days = (np.asarray(days, float) - 1) % YEAR + 1
        return np.array([np.interp(days, *curve) for curve in self._year.shares])

    def mix(self, values):
        return float(sum(share * values[name] for name, share in zip(SEASONS, self.shares(self.day))))
