import sys

import numpy as np

LAYERS = ("layer", "depth", "thickness", "ground", "ground_z", "owner")


def pack(scene, file):
    leafy, bare, snow, tops = scene._paint_valley()
    arrays = {f"{page}_{name}": getattr(canvas, name).astype(np.int16)
              for page, canvas in (("leafy", leafy), ("bare", bare)) for name in LAYERS}
    if any((arrays[f"leafy_{name}"] != getattr(leafy, name)).any() for name in LAYERS):
        raise ValueError("a layer does not fit into 16 bits")
    raised = tops != scene.land.heights
    np.savez_compressed(file, needed=snow.needed, mountain=snow.mountain.astype(np.int16), raised=raised, tops=tops[raised],
                        **arrays)


def unpack(scene, file, landscape, snow_map):
    with np.load(file) as arrays:
        pages = []
        for page in ("leafy", "bare"):
            canvas = landscape(scene.width, scene.height, scene.slots)
            for name in LAYERS:
                getattr(canvas, name)[:] = arrays[f"{page}_{name}"]
            pages.append(canvas)
        snow, tops = snow_map(scene.width, scene.height), scene.land.heights.copy()
        snow.needed[:], snow.mountain[:] = arrays["needed"], arrays["mountain"]
        tops[arrays["raised"]] = arrays["tops"]
    return *pages, snow, tops


if __name__ == "__main__":
    sys.dont_write_bytecode = True
    sys.path[:0] = sys.argv[1:3]
    from pixel_lake.scene import Scene

    pack(Scene(), sys.argv[3])
