import datetime
import os
import re
from pathlib import Path

from astral import Observer, SunDirection, sun

ZONES = Path("/usr/share/zoneinfo/zone.tab")
HORIZON = 90 + 32 / 120


def now():
    time = datetime.datetime.now()
    return time.hour + time.minute / 60 + time.second / 3600, time.date()


def _degrees(text):
    sign, digits = -1 if text[0] == "-" else 1, text[1:]
    whole = len(digits) - (4 if len(digits) > 5 else 2)
    parts = [digits[:whole], digits[whole:whole + 2], digits[whole + 2:] or 0]
    return sign * sum(int(part) / 60 ** n for n, part in enumerate(parts))


def place_of_zone(zone=None):
    zone = zone or os.path.realpath("/etc/localtime").partition("zoneinfo/")[2]
    try:
        lines = ZONES.read_text(encoding="utf-8").splitlines()
    except OSError:
        return None
    for line in lines:
        fields = line.split("\t")
        if line[:1] != "#" and len(fields) > 2 and fields[2] == zone:
            return tuple(_degrees(part) for part in re.findall(r"[+-]\d+", fields[1]))
    return None


def sun_table(year, place):
    if not place:
        return None
    observer, table = Observer(*place), []
    for number in range(365):
        date = (datetime.date(2001, 1, 1) + datetime.timedelta(days=number)).replace(year=year)
        try:
            times = [sun.time_of_transit(observer, date, HORIZON, way).astimezone()
                     for way in (SunDirection.RISING, SunDirection.SETTING)]
        except ValueError:
            return None
        table.append(tuple(time.hour + time.minute / 60 + time.second / 3600 for time in times))
    return table if all(rise < set_ for rise, set_ in table) else None
