from .seasons import day_number
from .sun import now
from .transition import Transition


class Director:
    def __init__(self, chosen, place=None):
        self.chosen, self.place = chosen, place
        self.transition, self.shown = None, None

    def moment(self, scene):
        hour, date = now()
        if date.year != scene.calendar_year:
            scene.begin_year(date.year, self.place)
        weather = None if self.chosen["weather"] == "natural" else self.chosen["weather"]
        if weather != scene.weather.forced:
            scene.weather.choose(weather)
        if self.chosen["holidays"] != scene.year.celebrating:
            scene.year.celebrate(self.chosen["holidays"])
        day, season, time = day_number(date), self.chosen["season"], self.chosen["time"]
        real = (season, time) == ("calendar", "real") and not self.transition
        scene.clock = None if real else (day, hour)
        if season != "calendar":
            day = scene.year.at(season).day
        if time != "real":
            hour = scene.year.at(day).hour_of(time) if isinstance(time, str) else time
        return hour, day

    def travel(self, scene, seconds):
        if self.shown:
            self.transition = Transition(seconds, *self.shown, *self.moment(scene))

    def render(self, scene, seconds, mouse=None):
        self.shown = self.moment(scene)
        step = self.transition and self.transition.at(seconds)
        if step:
            self.shown = step
        else:
            self.transition = None
        scene.unhurried = self.transition is not None or scene.unhurried and scene.behind
        return scene.render(*self.shown, seconds, mouse)
