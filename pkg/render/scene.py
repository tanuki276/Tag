"""Animate recorded movement, never a straight-line shortcut through a corner."""

from math import cos, pi, sin, tau
from random import Random

from pkg.render.characters import flag, mascot
from pkg.render.graphics import Scene, camera, rotation
from pkg.render.park import board, podium, prizes, world
from pkg.render.playground import floating_floor, snowball, traffic_light


def smooth(value):
    x = max(0, min(1, value))
    return x * x * (3 - 2 * x)


def travel(path, fraction):
    if len(path) < 2:
        return path[0], (0, 0), 0.0
    progress = fraction * (len(path) - 1)
    idx = min(int(progress), len(path) - 2)
    first, second = path[idx], path[idx + 1]
    phase = progress - idx
    amount = smooth(phase) * 0.6 + phase * 0.4
    dy, dx = second[0] - first[0], second[1] - first[1]
    return (first[0] + amount * dy, first[1] + amount * dx), (dy, dx), phase


def receiver(batch, ground, size=1):
    x, y, z = ground
    batch.add("plane", (x, y + 0.008, z), (1.29 * size, 1, 1.29 * size), "FFFFFF", material=6)


def paint_tiles(scene, frame, size):
    from pkg.render.characters import TEAMS

    for pos, team in frame.territory.items():
        scene.add("tile", world(pos, size, 0.018), (0.491, 0.028, 0.491), TEAMS[team][0])


def bursts(scene, replay, moment):
    # Actual pickups and tags trigger short bursts with ballistic trajectories.
    for turn in range(max(1, moment.turn - 2), moment.turn + 1):
        age = (moment.turn - turn + moment.fraction) / 3
        for event in replay.frames[turn].result.events:
            if event.kind in {"cover", "sneak"}:
                continue
            x, _, z = world(event.pos, len(replay.grid))
            color = {
                "star": "FFE165",
                "snow_hit": "B7EEFF",
                "snow_miss": "EAFEFF",
                "splash": "9BFFF7",
                "key": "FFDA55",
                "freeze": "9EEBFF",
                "rescue": "42ECAE",
                "convert": "FF6845",
                "score": "FFEC8A",
            }.get(event.kind, "FFF7D7")
            for i in range(9):
                theta = i * tau / 9
                radius = 0.16 + age * (0.67 + (i % 3) * 0.1)
                height = 0.41 + (2.4 + 0.5 * (i % 3)) * age - 2.9 * age * age
                p = (x + radius * cos(theta), height, z + radius * sin(theta))
                scene.add(
                    "star" if i % 2 and event.kind not in {"snow_miss", "splash"} else "small",
                    p,
                    max(0.005, (1 - age) * 0.115),
                    color,
                    rotation(pitch=-0.65, roll=theta + age * 3),
                    3,
                )


def lineup(replay, final):
    actors = list(replay.frames[-1 if final else 0].actors.values())
    if final:
        winner = replay.report["winner"]
        winning = [
            a
            for a in actors
            if a["a_id"] == winner
            or a["team"] == winner
            or (winner == "hunters" and a["is_oni"])
            or (winner == "runners" and not a["is_oni"] and a["alive"] and not a["frozen"])
        ]
        if winning:
            actors = sorted(winning, key=lambda a: not a["escaped"])
        elif replay.mode == "treasure":
            actors = [a for a in actors if a["score"] == max(replay.report["scores"].values())]
    elif any(a["is_oni"] for a in actors):
        actors = [a for a in actors if not a["is_oni"]][:2] + [
            next(a for a in actors if a["is_oni"])
        ]
    elif actors[0]["team"] and len(actors) >= 4:
        actors = [actors[2], actors[3], actors[0]]
    return actors[:3]


def portrait(replay, moment):
    scene, shadows = Scene(), Scene()
    final = moment.section == "result"
    cast = lineup(replay, final)
    marks = {
        1: [(1.46, 0, 0.18)],
        2: [(0.85, 0, 0.17), (2.25, 0, 0.12)],
        3: [(1.44, 0, 0.5), (2.56, 0, -0.18), (0.31, 0, -0.23)],
    }[len(cast)]
    for i, (actor, pos) in enumerate(zip(cast, marks, strict=True)):
        size = 1.63 if len(cast) == 1 else (1.32 if len(cast) == 2 or i == 0 else 1.09)
        mascot(
            scene,
            actor,
            pos,
            moment.seconds,
            yaw=(-0.09, -0.32, 0.16)[i],
            pitch=0.21,
            size=size,
            wave=i == 0 or final,
            close=True,
            joy=final and i == 0,
        )
        receiver(shadows, pos, size)
    if final:
        rng = Random(19)
        for i in range(85):
            x = rng.uniform(-3.65, 3.65)
            z = rng.uniform(-1.45, 1.0)
            t = moment.elapsed * rng.uniform(1.22, 1.8) + rng.random() * 4.8
            y = 3.85 - (t % 4.3)
            if y < 0 or (z > 0 and y < 1.55 and x > -0.3):
                continue
            scene.add(
                "block",
                (x + 0.19 * sin(3 * t), y, z),
                (0.026, 0.063, 0.012),
                ("FF7166", "FFC746", "48CFEE", "FF95D5")[i % 4],
                rotation(yaw=t * 4, pitch=t * 3, roll=t * 5),
                1,
            )
    return scene, shadows


def players(replay, moment, yaw, pitch):
    size = len(replay.grid)
    frame = replay.frames[moment.turn]
    nxt = replay.frames[min(replay.turns, moment.turn + 1)].result
    scene, shadows = Scene(), Scene()
    for key, actor in frame.actors.items():
        if not actor["alive"] or actor["escaped"]:
            continue
        action = nxt.actions.get(key) if moment.turn < replay.turns else None
        path = action.path if action else [actor["pos"]]
        pos, direction, phase = travel(path, moment.fraction)
        height = 0.045 if frame.territory else 0
        if replay.mode == "capture_the_flag" and actor["pos"] in replay.bases.values():
            height = 0.09
        if replay.mode == "last_tile" and action:
            height = (
                0.24 * sin(pi * moment.fraction) if len(path) > 1 else -0.96 * moment.fraction**2
            )
        foot = world(pos, size, height)
        if replay.mode == "snowball":
            if action and "_aim" in action.status_update:
                snowball(scene, path[0], action.status_update["_aim"], size, moment.fraction)
            elif not actor["cooldown"] and not actor["stun"]:
                scene.add("ball", (foot[0] + 0.36, foot[1] + 0.48, foot[2] + 0.18), 0.146, "F8FFFF")
        # In a swap, an arcing hop keeps the two bodies visually separate.
        if action and key in nxt.intents:
            for other, move in nxt.actions.items():
                if (
                    key < other
                    and len(move.path) > 1
                    and path[0] == move.path[-1]
                    and move.path[0] == path[-1]
                ):
                    foot = (foot[0], foot[1] + 0.79 * sin(pi * moment.fraction), foot[2])
                    break
        dx = direction[1] * cos(yaw) - direction[0] * sin(yaw)
        old_path = frame.result.actions[key].path if key in frame.result.actions else []
        if len(old_path) > 1:
            old_dx = (old_path[-1][1] - old_path[-2][1]) * cos(yaw) - (
                old_path[-1][0] - old_path[-2][0]
            ) * sin(yaw)
            dx = old_dx + (dx - old_dx) * smooth(min(1, 2.2 * moment.fraction))
        size_factor = 1.0
        if action and action.target_pos != path[-1]:
            # Defenders send the raider back to base. Pop out, never slide across walls.
            size_factor = max(0.04, 1 - smooth((moment.fraction - 0.52) * 2.1))
        if old_path and old_path[-1] != actor["pos"]:
            size_factor = max(0.04, smooth(moment.fraction * 2))
        tactic = nxt.intents[key].metadata["mode"] if key in nxt.intents else ""
        mascot(
            scene,
            actor,
            foot,
            moment.seconds,
            yaw=yaw + 0.55 * dx,
            pitch=pitch * 0.77,
            phase=phase,
            moving=len(path) > 1,
            size=size_factor,
            scared=tactic in {"evade", "break_sight"}
            or bool(replay.mode == "last_tile" and action and len(path) == 1),
            close=bool(moment.shot),
            counting=tactic == "count",
        )
        receiver(
            shadows, world(pos, size, 0 if replay.mode == "last_tile" else height), size_factor
        )
        if len(path) > 2:
            for i in (0, 1):
                offset = 0.42 + i * 0.22
                scene.add(
                    "small",
                    (
                        foot[0] - direction[1] * offset,
                        0.115 + 0.085 * i,
                        foot[2] - direction[0] * offset,
                    ),
                    0.093 - i * 0.027,
                    "FFFAEE",
                )
    if replay.mode != "last_tile":
        prizes(scene, frame, size, moment.seconds)
        for pos in frame.items:
            receiver(shadows, world(pos, size), 0.75)
    if replay.mode == "red_light":
        traffic_light(scene, replay, moment.turn)
    if replay.mode == "capture_the_flag":
        for team, pos in replay.bases.items():
            if not frame.flags[team]:
                flag(
                    scene,
                    world(pos, size, 0.1),
                    team,
                    yaw=0.25 * sin(moment.seconds * 3),
                    scale=1.45,
                )
    bursts(scene, replay, moment)
    return scene, shadows


class Stage:
    def __init__(self, graphics, replay):
        self.graphics = graphics
        self.replay = replay
        self.aspect = graphics.width / graphics.height
        graphics.upload("park", board(replay))
        graphics.upload("podium", podium(replay))

    def render(self, moment):
        g = self.graphics
        size = len(self.replay.grid)
        layers = ["cast"]
        if moment.section != "game":
            background = "podium"
            scene, shadows = portrait(self.replay, moment)
            lens = camera((0, 0.85, 0), 3.8, 0.0, 0.22, self.aspect)
        else:
            background = "park"
            if moment.shot:
                shot = moment.shot
                center = world(shot.center, size, 0.37)
                yaw = -0.36 if center[0] > 0 else 0.36
                pitch = 0.58
                lens = camera(center, 5.57, yaw, pitch, self.aspect)
            else:
                yaw, pitch = 0.12, 0.81
                lens = camera((0, 0, 0.94), size * 0.98, yaw, pitch, self.aspect)
            scene, shadows = players(self.replay, moment, yaw, pitch)
            if self.replay.mode in {"territory", "last_tile"}:
                tiles = Scene()
                if self.replay.mode == "last_tile":
                    floating_floor(tiles, self.replay, moment)
                else:
                    paint_tiles(tiles, self.replay.frames[moment.turn], size)
                g.upload("paint", tiles)
                layers.append("paint")
        g.upload("cast", scene)
        g.upload("shadows", shadows)
        return g.render(layers, lens, moment.seconds, background=background, shadows="shadows")
