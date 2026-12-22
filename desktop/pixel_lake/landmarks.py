import math

from .lighting import REFLECTED
from .noise import hash01
from .sky import elevator_step
from .tools import inside
from .trees import conifer


def whole(point):
    return round(point[0]), round(point[1])


FAIRY = ("fairy_gold", "fairy_blue", "fairy_red", "fairy_green", "fairy_orange", "fairy_rose")
BUILDINGS = [
    (-16, 4, 28, True), (-9, 4, 16, False),
    (12, 4, 24, True), (19, 5, 17, False), (27, 6, 14, False),
]


def paint_tower(canvas, left, width, top, bottom, windows_to, mist_from=999):
    for x in range(left, left + width):
        side = "L" if x == left else "R" if x == left + width - 1 else "F"
        for y in range(top, bottom):
            if hash01(x, y, 33) > (y - mist_from) / 9:
                canvas.dot(x, y, f"tower:{side}")
    for y in range(top + 2, windows_to, 3):
        for x in range(left + 1, left + width - 1):
            if hash01(x, y, 34) > 0.45:
                canvas.dot(x, y, f"window:{(left + y) % 3}")


def paint_city(canvas, scene):
    x, base = scene["elevator"]["x"], scene["elevator"]["base_y"]
    for y in range(base):
        canvas.dot(x, y, f"elevator:{elevator_step(scene, y)}")
    for dx, width, height, pointed in BUILDINGS:
        top = base + 8 - height
        paint_tower(canvas, x + dx, width, top, base + 14, windows_to=base + 3, mist_from=base + 4)
        if pointed:
            for i in range(5):
                canvas.dot(x + dx + width // 2, top - 1 - i, "tower:F")
            canvas.dot(x + dx + width // 2, top - 6, "beacon:0")
    for i in range(32):
        half, y = 1 + int((i / 32) ** 2.2 * 8), base - 26 + i
        for dx in range(-half, half + 1):
            canvas.dot(x + dx, y, "tower:L" if dx < -half / 3 else "tower:R" if dx > half / 3 else "tower:F")
        if i % 8 == 7:
            for dx in range(-half - 1, half + 2):
                canvas.dot(x + dx, y, "tower:T")
        if i % 3 == 1:
            canvas.dot(x, y, f"elevator:{elevator_step(scene, y)}")


def fairy(number):
    return f"{FAIRY[number % len(FAIRY)]}:{number // len(FAIRY) % 2}"


def paint_cabin(canvas, cabin, festive=False):
    x0, y0, long, deep = cabin["x"], cabin["y"], cabin["long"], cabin["deep"]
    wall, roof = cabin["wall"], cabin["roof"]

    def at(along, across, up):
        return x0 + along - across, y0 + (along + across) / 2 - up

    for i in range(-3, long + deep + 5):
        x = x0 - deep + i
        y = y0 + deep / 2 + i / 2 + 1 if i < long else y0 + long + deep / 2 - i / 2 + 1
        canvas.dot(x, round(y), "grass:D")
        canvas.dot(x, round(y) + 1, "grass:S")

    def logs(up, at_corner, side):
        if up < 2:
            return "stone:S" if up == 0 else f"stone:{side}"
        if at_corner:
            return "log_dark:F" if up % 4 == 1 else f"log:{side}"
        return ("log:F", "log:" + side, "log_dark:" + side, "log_dark:S")[(1 - up) % 4]

    for a in range(long + 1):
        x, floor = at(a, deep, 0)
        for up in range(wall + 1):
            slot = logs(up, a < 2 or a > long - 2, "L")
            in_window = (a - 5) % 15
            if 5 <= up <= 11 and 5 <= a < 29 and in_window < 8:
                frame = up in (5, 11) or in_window in (0, 7)
                cross = in_window == 4 or up == 8
                slot = "wood_top:L" if frame else "wood:S" if cross else "cabin_window:0"
                if festive and not frame and not cross and (a + up) % 3 == 0:
                    slot = fairy(a + 3 * up)
            canvas.dot(round(x), int(floor) - up, slot)
    for d in range(deep + 1):
        x, floor = at(long, d, 0)
        peak = wall + roof * (1 - abs(d - deep / 2) / (deep / 2))
        for up in range(int(peak) + 1):
            slot = logs(up, d < 2 or d > deep - 2, "R")
            if 4 <= d <= 10 and 1 <= up <= 11:
                slot = "wood_dark:F" if d in (4, 10) or up == 11 else "wood:R" if d % 2 else "wood:S"
                if 7 <= up <= 9 and 6 <= d <= 8:
                    slot = "cabin_window:0"
                elif festive and 6 <= up <= 10 and 5 <= d <= 9:
                    slot = "ribbon:F" if up == 6 and 6 <= d <= 8 else "wreath:F" if (d + up) % 3 else "wreath:T"
                elif (d, up) == (9, 5):
                    slot = "steel:L"
            elif 14 <= d <= 20 and 5 <= up <= 11:
                frame = d in (14, 20) or up in (5, 11)
                slot = "wood_top:R" if frame else "wood:S" if d == 17 else "cabin_window:0"
            elif (d - deep / 2) ** 2 + (up - wall - 5) ** 2 < 5:
                slot = "cabin_window:0"
            canvas.dot(round(x), int(floor) - up, slot)
    for i in range(3):
        for d in range(4, 11):
            x, y = at(long + 1 + i, d, 0)
            canvas.dot(round(x), int(y), "stone:T" if i < 2 else "stone:S")

    eave, over = deep + 3.5, 3
    drop = roof * 2 / deep * 3.5
    ridge_a, ridge_b = at(-over, deep / 2, wall + roof + 1), at(long + over, deep / 2, wall + roof + 1)
    eave_b, eave_a = at(long + over, eave, wall + 1 - drop), at(-over, eave, wall + 1 - drop)

    def shingle(x, y):
        row = round(y - (x - ridge_a[0]) / 2)
        if row % 3 == 0:
            return "roof_dark:L"
        if (round(x) + (row // 3) * 2) % 5 == 0 and row % 3 == 2:
            return "roof_dark:F"
        return "roof:T" if row < 2 or hash01(round(x) // 4, row // 3, 12) > 0.86 else "roof:L"
    canvas.polygon([ridge_a, ridge_b, eave_b, eave_a], shingle)
    canvas.line(whole(eave_a), whole(eave_b), "roof_dark:S")
    canvas.line(whole(ridge_a), whole(ridge_b), "roof:F")
    back = at(long + over, 0, wall + 1)
    for end in (eave_b, back):
        for dy, slot in ((0, "wood_top:R"), (1, "wood:R"), (2, "wood_dark:S")):
            (ax, ay), (bx, by) = whole(ridge_b), whole(end)
            canvas.line((ax, ay + dy), (bx, by + dy), slot)

    if festive:
        for start, end in ((eave_a, eave_b), (eave_b, ridge_b), (ridge_b, back)):
            (ax, ay), (bx, by) = whole(start), whole(end)
            steps = max(abs(bx - ax), abs(by - ay))
            for i in range(0, steps, 3):
                canvas.dot(round(ax + (bx - ax) * i / steps), round(ay + (by - ay) * i / steps), fairy(i // 3))

    top_x, top_y = chimney_top(cabin)
    cx, cy = whole((top_x - 2, top_y + 13))
    for up in range(13):
        for dx in range(5):
            side = "L" if dx < 2 else "F" if dx < 4 else "S"
            if hash01(dx // 2, up // 2, 13) > 0.7 and up < 11:
                side = "S"
            canvas.dot(cx + dx, cy - up + (dx + 1) // 2, f"stone:{'T' if up >= 11 else side}")


def chimney_top(cabin):
    long_way, across, up = 9, cabin["deep"] / 2 + 3, cabin["wall"] + cabin["roof"] - 1
    return cabin["x"] + long_way - across + 2, cabin["y"] + (long_way + across) / 2 - up - 13


def paint_woodpile(canvas, pile):
    for x in range(20):
        ground = pile["y"] + x // 2
        for up in range(9):
            shifted = x + (up // 3) * 2
            slot = "log_dark:S" if up % 3 == 0 or shifted % 4 == 0 else "wood_top:L" if shifted % 4 < 3 else "log:F"
            canvas.dot(pile["x"] + x, ground - up, slot)
        canvas.dot(pile["x"] + x, ground - 9, "log:T")
        canvas.dot(pile["x"] + x + 1, ground - 10, "log:F")
        canvas.dot(pile["x"] + x, ground + 1, "grass:D")


def paint_tree_glow(canvas, tree):
    wide, deep = tree["glow"]
    for dy in range(-deep, deep + 1):
        for dx in range(-wide, wide + 1):
            if (dx / wide) ** 2 + (dy / deep) ** 2 < hash01(dx, dy, 48) ** 0.7:
                canvas.dot(tree["x"] + dx, tree["y"] + dy, "lawn_glow:F")


def paint_christmas_tree(canvas, tree):
    shape = conifer(canvas.slots, "christmas", tree["size"], tree["seed"])
    height, width = shape.shape
    left, top = tree["x"] - width // 2, tree["y"] - height + 1
    for row in range(height):
        for column in range(width):
            if shape[row, column] < 0:
                continue
            slot, turn = int(shape[row, column]), row * 2 - column
            if 3 < row < height - 3 and turn % 14 < 3 and column % 4 < 2:
                slot = fairy(turn // 14 * 3 + column // 4)
            canvas.dot(left + column, top + row, slot)
    for dx, dy in ((0, -2), (-1, -1), (0, -1), (1, -1), (-2, -1), (2, -1), (0, 0), (-1, 1), (1, 1)):
        canvas.dot(tree["x"] + dx, top + dy, "tree_star:0")


def door_path(cabin):
    start = (cabin["x"] + cabin["long"] - 4, cabin["y"] + (cabin["long"] + 8) // 2 + 2)
    end = (3, 4)
    return [(round(start[0] + (end[0] - start[0]) * t), round(start[1] + (end[1] - start[1]) * t + 20 * t * (1 - t)))
            for t in (i / 80 for i in range(81))]


def paint_path(canvas, cabin):
    for x, y in door_path(cabin):
        for dx in range(-3, 4):
            for dy in (-1, 0, 1):
                worn = hash01(x + dx, y + dy, 45)
                if worn > 0.13 * abs(dx) + 0.15 * abs(dy):
                    canvas.dot(x + dx, y + dy, "path:S" if worn > 0.93 else "path:T" if worn > 0.8 else "path:F")


def paint_dock(canvas, dock, is_water):
    reflected = REFLECTED * canvas.slots.count
    length, width = dock["length"], dock["width"]

    def wet(x, y):
        sx, sy = canvas.on_screen(x, y)
        return inside(is_water.shape, sy, sx) and is_water[sy, sx]

    for i in range(length + 1):
        for d in range(8, 15):
            x, y = i + width, -(i // 2) + width // 2 + d
            if wet(x, y) and hash01(x // 3, y, 46) > (d - 9) * 0.14:
                canvas.dot(x, y, canvas.slots["wood_dark:S"] + reflected)
    posts = range(8, length + 1, 17)
    for i in posts:
        for w in (0, width):
            for d in range(0, 12):
                for dx in (0, 1):
                    x, y = i + w + dx, -(i // 2) + w // 2 + d
                    if d < 9 or (wet(x, y) and d % 2):
                        canvas.dot(x, y, f"wood_dark:{'F' if dx == 0 and d < 8 else 'S'}")
    for i in range(length + 1):
        for w in range(width + 1):
            x, y = i + w, -(i // 2) + w // 2
            board, gap = (i + 4) // 4, (i + 4) % 4 == 0
            tone = ("F", "L", "F", "T")[int(hash01(board, 1, 47) * 4)]
            slot = "wood:S" if gap else f"wood_top:{tone}"
            if not gap and w in (1, width - 1) and i % 4 == 2:
                slot = "wood:F"
            canvas.dot(x, y, slot)
            canvas.dot(x, y + 1, slot)
        x, y = i + width, -(i // 2) + width // 2
        for d, slot in ((2, "wood:R"), (3, "wood:F"), (4, "wood_dark:S")):
            canvas.dot(x, y + d, slot)
    for i in posts:
        for w in (0, width):
            for dx in (0, 1):
                x, y = i + w + dx, -(i // 2) + w // 2
                canvas.dot(x, y - 3, "wood_top:T")
                canvas.dot(x, y - 2, "path:F")
                canvas.dot(x, y - 1, f"wood:{'L' if dx == 0 else 'S'}")
                canvas.dot(x, y, f"wood:{'F' if dx == 0 else 'S'}")
    for i in dock["lamps"]:
        x, y = i, -(i // 2)
        for up in (4, 5, 6):
            canvas.dot(x, y - up, "gear:F")
        for dx in (0, 1):
            canvas.dot(x + dx, y - 8, "gear:F")
            canvas.dot(x + dx, y - 7, "lamp:0")


def paint_boat(canvas, boat):
    length, width = boat["length"], boat["width"]
    for a in range(length + 1):
        half = width * math.sin(math.pi * min(0.08 + a / length * 0.86, 1)) ** 0.7
        lift = round(1.6 * (2 * a / length - 1) ** 2)
        for c in range(-round(half), round(half) + 1):
            x, y = boat["x"] + a + c, boat["y"] - a // 2 + c // 2 - lift
            rim = abs(c) >= round(half)
            bench = a % 8 in (4, 5) and 3 < a < length - 3
            slot = "wood_top:T" if rim else "wood_top:F" if bench else "wood_dark:F"
            canvas.dot(x, y, slot)
            if not rim:
                canvas.dot(x, y + 1, slot)
            if c == round(half):
                canvas.dot(x - 1, y, "wood_top:T")
                for d, slot in ((1, "wood:R"), (2, "wood:F"), (3, "wood_dark:F"), (4, "wood_dark:D")):
                    canvas.dot(x, y + d, slot)
                    canvas.dot(x - 1, y + d, slot)
    for i in range(14):
        canvas.dot(boat["x"] + 5 + i, boat["y"] - 3 - i // 3, "wood_top:L")
