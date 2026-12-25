"""Diorama construction. Scenery outside the rim is never a walkable tile."""

from dataclasses import dataclass
from math import cos, pi, sin, tau
from random import Random

from pkg.render.characters import TEAMS, blossom
from pkg.render.graphics import Scene, rotation


@dataclass(frozen=True)
class Garden:
    floor: str
    wall: str
    top: str
    trunk: str
    accent: str
    sea: str


GARDENS = {
    "snowball": Garden("ACDBF2", "5698D9", "E4F8FF", "8483B7", "FFBA4F", "6FC6E3"),
    "red_light": Garden("F0DE96", "257F67", "65C775", "9E6446", "EE6656", "5BCDCB"),
    "last_tile": Garden("71CEE7", "9C64A8", "EE99C5", "A05B54", "FFCA58", "6792E5"),
    "tag": Garden("B6DF81", "26876E", "53B961", "9F6650", "FFE162", "62CCEE"),
    "hide_and_seek": Garden("F5DCA3", "C46882", "FF9DB1", "A6635A", "FFF4D3", "78D1DE"),
    "maze": Garden("FFDF9E", "387AAF", "6AC9EA", "37638C", "FFCB44", "70D8CE"),
    "escape": Garden("AEE4AD", "5375A5", "8E9EEA", "77588B", "FFE368", "70CBEC"),
    "freeze_tag": Garden("CBF1F4", "498EC5", "91C4F6", "5280B7", "FFF9FF", "8CA6E5"),
    "infection": Garden("FFDC91", "BA5658", "FF904F", "A85443", "FFEC5D", "7BCFCF"),
    "treasure": Garden("C4E693", "1898A2", "5CD5BC", "A77954", "FFE676", "4ABBD8"),
    "capture_the_flag": Garden("F3E4A5", "487C60", "77BA6D", "9B7157", "FF995F", "67C2ED"),
    "territory": Garden("F3E8CE", "6B70A2", "A99CF0", "675886", "FFCA5E", "7ECDE6"),
}


def world(pos, size, height=0):
    return pos[1] - size // 2, height, pos[0] - size // 2


def leaves(s, pos, radius, angle, color="5BAD55"):
    plant = s.group(pos, rotation(yaw=angle), radius)
    for i in (-1, 0, 1):
        plant.add(
            "small",
            (i * 0.42, 0.4, 0),
            (0.32, 0.62, 0.23),
            color,
            rotation(roll=-i * 0.77, pitch=0.24 * i),
        )


def tree(s, pos, g, scale=1):
    tree = s.group(pos, scale=scale)
    tree.add("drum", (0, 0.42, 0), (0.165, 0.45, 0.165), g.trunk)
    tree.add("ball", (0, 1.05, 0), (0.64, 0.63, 0.64), g.wall)
    tree.add("ball", (-0.14, 1.39, -0.08), (0.56, 0.58, 0.58), g.top)
    tree.add("ball", (0.35, 1.2, 0.08), (0.39, 0.47, 0.43), g.top)
    for x, y, z in ((-0.37, 1.4, 0.38), (0.38, 1.26, 0.49), (0.005, 1.66, 0.417)):
        tree.add("small", (x, y, z), 0.096, g.accent, material=1)


def scenery(s, g, radius, rng):
    # A little archipelago, foam rings, floating petals and sun sparkles.
    s.add("tile", (0, -1.87, 0), (64, 0.07, 64), g.sea, material=4)
    for i in range(9):
        angle = tau * i / 9 + 0.21
        x = (radius + 4.9 + rng.random()) * cos(angle)
        z = (radius + 4.65 + rng.random()) * sin(angle)
        size = rng.uniform(0.7, 1.42)
        island = s.group((x, -1.8, z), scale=size)
        island.add("ball", (0, -0.08, 0), (1.15, 0.49, 1.05), "FFE2A7")
        island.add("ball", (0, 0.108, 0), (0.94, 0.385, 0.86), g.floor)
        island.add("ring", (0, 0.014, 0), (1.45, 0.018, 1.33), "BBF3FA")
        tree(island, (-0.12, 0.37, 0), g, 0.95)
        leaves(island, (0.45, 0.34, 0.24), 0.31, 0.6)
        blossom(island, (0.31, 0.52, 0.55), 0.16, pitch_color(g), rotation(pitch=-0.74))
    for _ in range(165):
        x, z = rng.uniform(-16, 16), rng.uniform(-14, 14)
        if max(abs(x), abs(z)) < radius:
            continue
        scale = rng.uniform(0.6, 1.8)
        s.add("small", (x, -1.773, z), (0.15 * scale, 0.025, 0.038 * scale), "BCF7F8")
        if rng.random() < 0.28:
            s.add("small", (x, -1.763, z), (0.029 * scale, 0.034, 0.113 * scale), "EFFDFA")


def pitch_color(g):
    return "FF91AF" if g.accent in {"FFF9FF", "FFE162", "FFCA5E"} else g.accent


def hedge(s, pos, g, rng, maze):
    block = s.group(pos)
    h = 0.50 if maze else 0.62
    block.add("block", (0, h * 0.5, 0), (0.466, h * 0.5, 0.466), g.wall)
    block.add("block", (0, h, 0), (0.485, 0.15, 0.485), g.top)
    if maze:
        block.add("tile", (0, h + 0.125, 0), (0.302, 0.036, 0.302), "99E0EF")
    elif rng.random() < 0.48:
        leaves(block, (-0.05, h + 0.146, 0), 0.16, rng.random() * pi, g.wall)
        if rng.random() < 0.57:
            blossom(block, (0.19, h + 0.192, 0.12), 0.135, "FFFCE1", rotation(pitch=-1.03))
    else:
        for _ in range(3):
            block.add(
                "small",
                (rng.uniform(-0.32, 0.32), h + 0.153, rng.uniform(-0.3, 0.30)),
                (0.069, 0.014, 0.037),
                g.wall,
                rotation(yaw=rng.random() * pi),
            )


def board(replay):
    s = Scene()
    g = GARDENS[replay.mode]
    rng = Random(replay.seed + 581)
    size = len(replay.grid)
    radius = size / 2 - 0.09
    scenery(s, g, radius, rng)
    s.add("tile", (0, -1.52, 0), (radius + 0.29, 0.32, radius + 0.29), "D0F8F5")
    s.add("tile", (0, -1.0, 0), (radius, 0.78, radius), "B4724F")
    s.add("tile", (0, -0.81, 0), (radius + 0.012, 0.094, radius + 0.012), "EEB96B")
    s.add("tile", (0, -0.494, 0), (radius + 0.076, 0.27, radius + 0.076), "FFDF9D")
    if replay.mode == "last_tile":
        s.add("tile", (0, -0.32, 0), (radius + 0.055, 0.114, radius + 0.055), g.floor, material=4)
    else:
        s.add("tile", (0, -0.219, 0), (radius + 0.055, 0.219, radius + 0.055), g.floor, material=5)
    for y in range(1, size - 1):
        for x in range(1, size - 1):
            p = world((y, x), size)
            if replay.grid[y, x]:
                hedge(s, p, g, rng, replay.mode == "maze")
            elif rng.random() < 0.31 and replay.mode not in {"territory", "last_tile"}:
                for k in range(2):
                    s.add(
                        "small",
                        (p[0] - 0.28 + k * 0.11, 0.005, p[2] + 0.31 - k * 0.097),
                        (0.045, 0.009, 0.074),
                        "FFF4CD",
                        rotation(yaw=0.6),
                    )
    # Four low borders frame the board without eclipsing the front row.
    for edge in range(4):
        side = s.group((0, 0, 0), rotation(yaw=edge * pi / 2))
        z = radius - 0.43
        side.add("block", (0, 0.068, z), (radius - 0.55, 0.09, 0.14), g.trunk)
        for x in range(-(size // 2 - 1), size // 2):
            if x % 2:
                side.add("drum", (x, 0.136, z), (0.138, 0.168, 0.138), "D5945F")
                side.add("drum", (x, 0.29, z), (0.143, 0.043, 0.143), "FFE3A4")
            else:
                leaves(side, (x, 0.064, z + 0.1), 0.304, rng.uniform(-0.4, 0.4))
                blossom(
                    side,
                    (x + 0.15, 0.27, z + 0.17),
                    0.131,
                    rng.choice((g.accent, "FF89A2", "FFFBD9")),
                    rotation(pitch=-1.07),
                )
        tree(side, (z - 0.17, 0.02, z - 0.12), g, 0.83 if edge in (0, 3) else 1.12)
    if replay.mode == "capture_the_flag":
        for team, pos in replay.bases.items():
            s.add("drum", world(pos, size, 0.036), (0.534, 0.05, 0.534), TEAMS[team][1])
            s.add("ring", world(pos, size, 0.091), (0.471, 0.03, 0.471), TEAMS[team][0])
    return s


def podium(replay):
    """A separate small stage for the introductions and winning team portrait."""
    g = GARDENS[replay.mode]
    s = Scene()
    rng = Random(replay.seed)
    # The title is composed on the left; the right side is the cast's stage.
    s.add("block", (0, 0, -10), (24, 14, 0.2), "82DCFF", material=7)
    for i in range(6):
        cloud = s.group((-6 + 2.48 * i, rng.uniform(1.22, 2.98), -7.3))
        for x, radius in [(-0.62, 0.56), (0.1, 0.91), (0.9, 0.52)]:
            cloud.add(
                "ball", (x, 0, 0), (radius, radius * 0.6, radius * 0.66), "FFF9F1", material=7
            )
    for i in range(10):
        s.add(
            "ball",
            (i * 1.5 - 7.2, -0.7, -5.3),
            (1.84, rng.uniform(1.3, 2.85), 1.48),
            g.top if i % 2 else g.wall,
            material=7,
        )
    s.add("drum", (0, -0.93, 0), (6.8, 0.875, 4.4), "FFD791")
    s.add("drum", (0, -0.16, 0), (6.76, 0.158, 4.4), g.floor, material=5)
    for i in range(14):
        x = (i - 6.5) * 0.81
        if i in (1, 2, 11, 12):
            tree(s, (x, 0, -2.61), g, 1.55 if i in (1, 12) else 1)
        s.add("ball", (x, 0.04, -2.58), (0.76, rng.uniform(0.36, 0.79), 0.54), g.top)
        leaves(s, (x, 0, -1.88), 0.3, rng.random())
        blossom(
            s,
            (x + 0.24, 0.2, -1.92),
            0.144,
            rng.choice((g.accent, "FFF2E2")),
            rotation(pitch=-0.86),
        )
    # Hanging pennants curve under gravity.
    for i in range(23):
        x = (i - 11) * 0.44
        y = 1.99 + 0.032 * x * x
        rot = rotation(roll=0.064 * x)
        s.add("block", (x, y, -2.13), (0.235, 0.014, 0.018), "92634E", rot)
        s.add(
            "horn",
            (x, y - 0.168, -2.13),
            (0.169, 0.17, 0.022),
            ("FF7166", "FFE250", "58D4CC", "F5A4DE")[i % 4],
            rotation(roll=pi + 0.064 * x),
        )
    for i in range(55):
        x = rng.uniform(-4.7, 4.7)
        z = rng.uniform(-1.6, 2.9)
        if abs(x - 1.4) <= 2.31 and -1.5 < z < 1.37:
            continue
        leaves(s, (x, 0, z), rng.uniform(0.1, 0.3), rng.random() * pi)
        if i % 2:
            blossom(
                s,
                (x + 0.13, 0.15, z + 0.09),
                rng.uniform(0.12, 0.195),
                rng.choice(("FF90B0", "FFF5D7", "FFDE58")),
                rotation(pitch=-1.0),
            )
    return s


def prizes(s, frame, size, seconds):
    for pos, kind in frame.items.items():
        x, _, z = world(pos, size)
        t = seconds * 3.2 + pos[0] + pos[1]
        bob = 0.061 * sin(t)
        obj = s.group((x, 0, z), rotation(yaw=sin(t * 0.58) * 0.36))
        if kind == "EXIT":
            color = "19C882" if frame.exit_open else "DA734B"
            obj.add("drum", (0, 0.054, 0), (0.51, 0.061, 0.51), color)
            obj.add("ring", (0, 0.117, 0), (0.446, 0.035, 0.446), "FFF7BF", material=3)
            for sign in (-1, 1):
                obj.add("drum", (sign * 0.404, 0.53, -0.185), (0.079, 0.52, 0.079), color)
            obj.add("block", (0, 1.04, -0.188), (0.544, 0.101, 0.105), color)
            obj.add(
                "star", (0, 1.11, -0.064), (0.271, 0.27, 0.096), "FFE050", rotation(pitch=-0.47), 3
            )
            if not frame.exit_open:
                obj.add("block", (0, 0.51, -0.185), (0.36, 0.43, 0.076), "925B49")
                obj.add("ball", (0, 0.55, -0.114), (0.105, 0.1, 0.075), "FFC527", material=3)
            continue
        item = obj.group((0, 0.39 + bob, 0), rotation(pitch=-0.54, roll=0.1 * sin(t)))
        if kind == "STAR":
            item.add("star", (0, 0, 0), (0.395, 0.395, 0.129), "FFBC05", material=3)
            item.add("star", (0, 0, 0.064), (0.267, 0.267, 0.089), "FFE825", material=3)
        elif kind == "KEY":
            key = item.group((0, 0, 0), rotation(roll=-0.64))
            key.add(
                "ring", (0, 0.161, 0), (0.217, 0.065, 0.217), "FFB60D", rotation(pitch=pi / 2), 3
            )
            key.add("block", (0, -0.149, 0), (0.055, 0.183, 0.061), "FFB60D", material=3)
            key.add("block", (0.087, -0.272, 0), (0.103, 0.05, 0.059), "FFB60D", material=3)
        elif kind == "DOLL":
            item.add("ball", (0, 0, 0), (0.21, 0.21, 0.16), "E765D6")
            for sign in (-1, 1):
                item.add("small", (0.143 * sign, 0.152, 0), 0.104, "FB88E4")
                item.add("small", (0.069 * sign, 0, 0.16), 0.028, "45253D")
        else:
            item.add("ball", (0, -0.042, 0), 0.211, "418FF5")
            item.add("drum", (0, 0.167, 0), (0.111, 0.077, 0.111), "FFF6EB")
