from .noise import hash01


def planned(settings, kind, seed, seconds, lasts):
    every = settings["every"]
    part = int(seconds // every)
    start = (part + float(hash01(part, seed, kind + 1)) * (1 - lasts / every)) * every
    if hash01(part, seed, kind) < settings["chance"] and 0 <= seconds - start < lasts:
        return start, part * 10 + kind
    return None
