import math

from .canvas import Canvas
from .landmarks import paint_tower


class FloatingTowers:
    def __init__(self, scene, slots):
        self.settings, self.slots = scene["floating_towers"], slots
        self.base = scene["elevator"]["x"], scene["elevator"]["base_y"]
        self.looks = [self._draw(tower, scene["size"]) for tower in self.settings["towers"]]

    def paint(self, picture, seconds, behind):
        for n, (tower, (rows, cols, slots)) in enumerate(zip(self.settings["towers"], self.looks)):
            turn = 2 * math.pi * seconds / self.settings["seconds"][n]
            up = round(self.settings["height"] * math.sin(turn + 2 * n))
            self._pulses(picture, seconds + 1.7 * n, behind, tower, rows.max() + 1 - up)
            shown = behind[rows - up, cols]
            picture[rows[shown] - up, cols[shown]] = slots[shown]

    def _pulses(self, picture, seconds, behind, tower, y):
        x, lasts = self.base[0] + tower["x"] + tower["width"] // 2, self.settings["pulse_seconds"]
        for n in range(2):
            age = (seconds / lasts + n / 2) % 1
            row, half = y + int(age * 7), 2 if age < 0.35 else 1 if age < 0.7 else 0
            for column in range(x - half, x + half + 1):
                if behind[row, column]:
                    picture[row, column] = self.slots["tower_light:0" if age < 0.5 else "tower_light:1"]

    def _draw(self, tower, size):
        canvas, (x, base) = Canvas(*size, self.slots), self.base
        left, width = x + tower["x"], tower["width"]
        bottom = base + tower["bottom"]
        paint_tower(canvas, left, width, bottom - tower["height"], bottom, windows_to=bottom - 2)
        for row in range(width // 2 + 3):
            half = max(width // 2 - (row + 1) // 2, 0)
            for dx in range(-half, half + 1):
                side = "L" if dx < 0 else "F" if dx == 0 else "S"
                canvas.dot(left + width // 2 + dx, bottom + row, f"tower:{side}")
        for dx in range(width):
            canvas.dot(left + dx, bottom, "tower_light:1")
        return canvas.pixels()
