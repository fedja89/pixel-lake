import threading


def clamp(value, low=0, high=1):
    return min(max(value, low), high)


class Preparation(threading.Thread):
    def __init__(self, prepare):
        super().__init__(daemon=True)
        self.prepare, self.result, self.error = prepare, None, None
        self.start()

    def run(self):
        try:
            self.result = self.prepare()
        except Exception as error:
            self.error = error

    def finished(self):
        if self.error:
            raise self.error
        return not self.is_alive()

    def wait(self):
        self.join()
        self.finished()
        return self.result


class Steps(Preparation):
    def __init__(self, steps):
        super().__init__(lambda: finish(steps))


def finish(steps):
    while True:
        try:
            next(steps)
        except StopIteration as end:
            return end.value


def smoothstep(way):
    return way * way * (3 - 2 * way)


def inside(shape, rows, cols):
    return (rows >= 0) & (rows < shape[0]) & (cols >= 0) & (cols < shape[1])
