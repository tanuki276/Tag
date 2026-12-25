"""Moving game props share the same clock as the recorded actions."""

from math import cos, sin

from pkg.engine.playground import signal
from pkg.render.graphics import rotation
from pkg.render.park import world

LIGHTS = {"go": "32DDA5", "warning": "FFCF37", "watch": "FF5259"}


def traffic_light(scene, replay, turn):
    unit = scene.group((0, 0, -len(replay.grid) // 2 + 1.83))
    unit.add("drum", (0, 0.82, 0), (0.079, 0.84, 0.079), "33324E")
    unit.add("block", (0, 1.71, 0), (1.04, 0.39, 0.16), "343459")
    unit.add("block", (0, 2.12, 0), (1.11, 0.065, 0.2), "FBF9E6")
    phase = signal(replay.seed, turn)
    for i, (name, color) in enumerate(LIGHTS.items()):
        x = (i - 1) * 0.66
        on = phase == name
        unit.add(
            "ball",
            (x, 1.72, 0.157),
            (0.248, 0.248, 0.129),
            color if on else "666988",
            material=7 if on else 1,
        )
        if on:
            unit.add("small", (x - 0.062, 1.798, 0.275), 0.052, "FFFEDA", material=7)


def snowball(scene, start, aim, size, progress):
    """A ballistic arc terminating at the aimed tile, even if the target moves away."""
    x, _, z = world(start, size)
    end_x, _, end_z = world(aim, size)
    for index in range(3):
        t = progress - 0.067 * index
        if t < 0:
            break
        pos = (x + (end_x - x) * t, 0.63 - 0.20 * t + 3.6 * t * (1 - t), z + (end_z - z) * t)
        scene.add(
            "ball",
            pos,
            (0.177, 0.091, 0.055)[index],
            "FFFFFF" if index == 0 else "DAF5FF",
            material=1,
        )


def floating_floor(tiles, replay, moment):
    frame = replay.frames[moment.turn]
    size = len(replay.grid)
    sinking = set()
    if moment.turn < replay.turns:
        sinking = set(replay.frames[moment.turn + 1].items) - frame.items.keys()
    for y in range(1, size - 1):
        for x in range(1, size - 1):
            p = (y, x)
            if replay.grid[p] or p in frame.items:
                continue
            # Tiles tilt and sink just after the step, then disappear under the water.
            tilt = max(0, (moment.fraction - 0.42) / 0.58) ** 2 if p in sinking else 0.0
            center = world(p, size, -0.124 - tilt * 0.42)
            color = "FFF09D" if (x + y) % 2 == 0 else "FFCA79"
            tile = tiles.group(
                center, rotation(roll=0.28 * tilt * cos(x), pitch=0.19 * tilt * sin(y))
            )
            tile.add("block", (0, 0, 0), (0.476, 0.126, 0.476), color)
            if p in sinking:
                tile.add("ring", (0, 0.128, 0), (0.332, 0.018, 0.332), "FC9862")
