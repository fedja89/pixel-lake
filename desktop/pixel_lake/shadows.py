import math

import numpy as np


class Shadows:
    def __init__(self, settings, ground_top, tops, canvases):
        self.settings, self.tops = settings, tops.astype(np.float32)
        self.receivers = []
        for canvas in canvases:
            rows, cols = np.nonzero(canvas.depth >= 0)
            z = canvas.depth[rows, cols]
            behind = np.maximum(z - canvas.thickness[rows, cols], 0)
            height = ground_top + z - rows
            self.receivers.append((canvas.depth.shape, rows, cols, z, behind, height))

    def cast(self, sun_x, progress, daylight):
        s, (length, width) = self.settings, self.tops.shape
        noon = s["noon_sun"][0] + (s["noon_sun"][1] - s["noon_sun"][0]) * daylight
        angle = max(s["lowest_sun"], noon * math.sin(math.pi * progress))

        zs, start = np.arange(length, dtype=np.float32)[:, None], s["sun_distance"]
        finest = 1 / (length + start)
        first = -sun_x / start
        lanes = np.arange(first, (width - sun_x) / start, finest, dtype=np.float32)
        xs = np.rint(sun_x + lanes * (zs + start)).astype(np.int32)
        padded = np.pad(self.tops, ((0, 0), (1, 1)))
        cells = np.clip(xs + 1, 0, width + 1) + np.arange(length, dtype=np.int32)[:, None] * (width + 2)
        heights = padded.ravel().take(cells)

        sink = math.tan(math.radians(angle)) * np.hypot(np.float32(s["row_depth"]), lanes)
        reach = np.maximum.accumulate(heights + zs * sink, axis=0)

        masks = []
        for shape, rows, cols, z, behind, height in self.receivers:
            lane = np.rint(((cols - sun_x) / (z + start) - first) / finest).astype(int)
            lane = np.clip(lane, 0, len(lanes) - 1)
            shade = np.zeros(shape, bool)
            shade[rows, cols] = (reach[behind, lane] - z * sink[lane] > height + 0.5) & (behind > 0)
            masks.append(shade)
        return masks
