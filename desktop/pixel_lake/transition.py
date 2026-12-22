import math

from .seasons import YEAR

DAYS_FOR_A_YEAR, SECONDS_PER_DAY, TIME_SECONDS = 5, 4.5, 8
A_BIT_BACK, SOFT = 0.96, 0.2


def _forwards(start, goal, whole):
    way = (goal - start) % whole
    return way if 0.001 < way / whole < A_BIT_BACK else 0


def _gently(way):
    if way > 0.5:
        return 1 - _gently(1 - way)
    return (way ** 2 / (2 * SOFT) if way < SOFT else way - SOFT / 2) / (1 - SOFT)


class Transition:
    def __init__(self, seconds, hour, day, goal_hour, goal_day):
        self.started, self.hour, self.day = seconds, hour, day
        self.days, self.hours = _forwards(day, goal_day, YEAR), _forwards(hour, goal_hour, 24)
        self.lasts = TIME_SECONDS * math.sqrt(self.hours / 24)
        if self.days:
            rest, wanted = (goal_hour - hour) % 24 / 24, DAYS_FOR_A_YEAR * math.sqrt(self.days / YEAR)
            passing = rest + max(round(wanted - rest), rest < 0.5)
            self.hours, self.lasts = passing * 24, passing * SECONDS_PER_DAY

    def at(self, seconds):
        age = seconds - self.started
        if age >= self.lasts:
            return None
        way = _gently(age / self.lasts)
        return (self.hour + self.hours * way) % 24, (self.day - 1 + round(self.days * way)) % YEAR + 1
