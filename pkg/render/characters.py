"""Original Koromaru mascots built from rounded, articulated 3D shapes."""

from math import cos, pi, sin

from pkg.render.graphics import IDENTITY, Scene, rotation

# Card, body, feet/ears and cheek colors.
CAST = [
    ("ソラ", "Sora", "5CC7FF", "328ED8", "FF92A9"),
    ("モモ", "Momo", "FF97BA", "E95E91", "FF5981"),
    ("ユズ", "Yuzu", "FFCF44", "F69239", "FF8562"),
    ("スミレ", "Sumire", "BB9CFF", "9068DB", "F576AB"),
    ("ラムネ", "Ramune", "54E1CC", "16AE9D", "FF889E"),
    ("ミルク", "Milk", "FFF1D4", "E9AC81", "FF91A1"),
]
TEAMS = {"mint": ("37DBD1", "118E9B"), "peach": ("FF896F", "DD4B4C")}
EYE = "302033"
CREAM = "FFF6E2"


def identity(actor):
    return int(actor["a_id"][-2:]) if actor["job"] != "ORACLE" else 5


def colors(actor):
    idx = identity(actor)
    if actor["is_oni"]:
        return ("FF524F", "B52940", "FF9C70") if idx % 2 == 0 else ("FF7345", "CE3837", "FFAF71")
    if actor["team"]:
        return *TEAMS[actor["team"]], "FF8F9E"
    return CAST[idx % len(CAST)][2:]


def mascot_name(actor, jp):
    if actor["is_oni"]:
        return "オニ" if jp else "Oni"
    return CAST[identity(actor) % len(CAST)][0 if jp else 1]


def sprout(model, sway):
    stem = model.group((0, 0.39, -0.025), rotation(roll=sway))
    stem.add("ball", (0, 0.07, 0), (0.022, 0.12, 0.021), "45842E")
    for s, color in ((1, "75D348"), (-1, "9BE53E")):
        stem.add(
            "ball", (0.099 * s, 0.164, 0), (0.137, 0.065, 0.076), color, rotation(roll=s * 0.54), 1
        )


def blossom(model, center, radius=0.08, color="FFF8E5", rot=IDENTITY):
    unit = model.group(center, rot, radius)
    for i in range(5):
        t = i * (2 * pi / 5)
        unit.add("small", (0.66 * sin(t), 0.66 * cos(t), 0), (0.47, 0.51, 0.26), color)
    unit.add("small", (0, 0, 0.18), (0.43, 0.43, 0.24), "FFC52F", material=3)


def flag(scene, pos, team, yaw=0, scale=1):
    cloth, trim = TEAMS[team]
    model = scene.group(pos, rotation(yaw=yaw), scale)
    model.add("drum", (0, 0.45, 0), (0.027, 0.45, 0.027), "8D5D4E")
    model.add("ball", (0, 0.92, 0), 0.063, "FFD45A", material=3)
    model.add("block", (0.23, 0.675, 0.01), (0.24, 0.16, 0.028), trim)
    model.add("block", (0.225, 0.694, 0.02), (0.236, 0.142, 0.033), cloth)
    model.add("star", (0.235, 0.7, 0.063), (0.111, 0.111, 0.023), "FFFCE6")


def accessory(model, actor, idx, main, dark, sway):
    if actor["is_oni"]:
        # Round, striped candy horns and a forehead tuft.
        for sign in (-1, 1):
            horn = model.group(
                (0.219 * sign, 0.324, -0.015), rotation(roll=-sign * 0.36 + sway * 0.25)
            )
            horn.add("horn", (0, 0.105, 0), (0.106, 0.15, 0.106), "FFDA59", material=1)
            horn.add("drum", (0, 0.077, 0), (0.082, 0.021, 0.082), "B46239")
        for i in (-1, 0, 1):
            model.add("ball", (i * 0.079, 0.396 - abs(i) * 0.015, 0.05), 0.086, dark, material=1)
    elif actor["job"] == "ORACLE" or actor["role"] == "GUARD":
        for i in (-1, 0, 1):
            model.add(
                "horn",
                (0.095 * i, 0.438, 0.036),
                (0.086, 0.117, 0.088),
                "FFC33C",
                rotation(roll=-i * 0.37),
                3,
            )
            model.add("small", (0.13 * i, 0.55, 0.036), 0.03, "FF7849", material=3)
        model.add("drum", (0, 0.408, 0.04), (0.161, 0.04, 0.161), "FFAF1C", material=3)
    elif idx % 6 in (0, 4):
        sprout(model, sway)
    elif idx % 6 in (1, 5):
        for sign in (-1, 1):
            ear = model.group((0.168 * sign, 0.448, -0.02), rotation(roll=-sign * 0.23 + sway))
            ear.add("ball", (0, 0, 0), (0.103, 0.22, 0.085), main, material=1)
            ear.add("ball", (0, 0.022, 0.06), (0.058, 0.151, 0.028), dark)
        blossom(model, (0.26, 0.341, 0.157), 0.081)
    elif idx % 6 == 2:
        for i in (-1, 0, 1):
            model.add(
                "ball",
                (i * 0.072, 0.413, 0.002),
                (0.06, 0.124, 0.049),
                dark,
                rotation(roll=-i * 0.65 + sway),
                1,
            )
    else:
        for sign in (-1, 1):
            model.add("ball", (0.273 * sign, 0.316, 0), (0.13, 0.13, 0.084), main, material=1)
            model.add("ball", (0.273 * sign, 0.316, 0.06), (0.082, 0.08, 0.04), dark)
        model.add(
            "star", (-0.268, 0.268, 0.225), (0.079, 0.079, 0.038), "FFD53F", rotation(roll=0.3), 3
        )


def face(model, blush, blink, joy, scared):
    # Features follow the curvature of the face. Local +Z is the nose direction.
    for sign in (-1, 1):
        cheek = model.group((sign * 0.225, -0.036, 0.365), rotation(yaw=sign * 0.54))
        cheek.add("ball", (0, 0, 0), (0.077, 0.04, 0.016), blush, material=1)
        for k in (-1, 1):
            cheek.add(
                "small",
                (k * 0.017, 0.002, 0.016),
                (0.0045, 0.014, 0.004),
                "FFDBD8",
                rotation(roll=-0.34),
            )
        eye = model.group((sign * 0.149, 0.042, 0.404), rotation(yaw=sign * 0.348))
        if joy or blink:
            for side in (-1, 1):
                eye.add(
                    "ball",
                    (side * 0.021, 0, 0),
                    (0.036, 0.014, 0.012),
                    EYE,
                    rotation(roll=-side * (0.62 if joy else 0.08)),
                    2,
                )
        else:
            eye.add("ball", (0, 0, 0), (0.051, 0.073, 0.022), EYE, material=2)
            eye.add("small", (-0.013, 0.029, 0.022), (0.016, 0.019, 0.006), "FFFFFF")
            eye.add("small", (0.016, -0.022, 0.021), 0.008, "FFDCD9")
    if scared or joy:
        model.add("ball", (0, -0.055, 0.428), (0.045, 0.056, 0.014), EYE, material=2)
        model.add("ball", (0, -0.076, 0.44), (0.031, 0.024, 0.006), "FF8381")
    else:
        model.add("smile", (0, -0.003, 0.429), (0.067, 0.064, 0.053), EYE, material=2)
        for sign in (-1, 1):
            model.add("small", (0.049 * sign, -0.047, 0.429), 0.0105, EYE, material=2)


def mascot(
    scene: Scene,
    actor,
    ground,
    time,
    *,
    yaw=0,
    pitch=0.42,
    phase=0,
    moving=False,
    size=1,
    joy=False,
    scared=False,
    wave=False,
    close=False,
    counting=False,
):
    """A bouncing gait, flexible ears, blinking, a grounded landing and a victory pose."""
    idx = identity(actor)
    main, dark, blush = colors(actor)
    frozen = actor["frozen"]
    if frozen:
        main, dark, blush = "A2EBFF", "509EDC", "70B7FF"
    t = time + idx * 0.381
    bob = sin(t * 4.1)
    walk = sin(pi * phase) if moving else 0.0
    stride = sin(2 * pi * phase) if moving else 0.0
    bounce = abs(sin(t * 5.6)) * 0.22 if joy else 0.0
    height = 0.494 + (0.135 * walk + bounce + 0.009 * bob if not frozen else 0)
    stretch = 1.0 + (0.094 * walk - 0.035 if moving else 0.019 * bob)
    sway = 0.16 * sin(4.2 * t) + stride * 0.15
    obj = scene.group(ground, rotation(yaw), size)
    body = obj.group(
        (0, height, 0),
        rotation(roll=0.054 * stride + (bob * 0.045 if wave else 0)),
        (stretch**-0.5, stretch, stretch**-0.5),
    )
    body.add("pearl" if close else "ball", (0, 0, 0), 0.43, main, material=1)
    body.add("ball", (0, -0.218, 0.28), (0.237, 0.163, 0.108), CREAM, rotation(pitch=0.62), 1)
    for sign in (-1, 1):
        foot_height = 0.106 + 0.135 * walk + bounce + max(0, stride * sign) * 0.065
        obj.add(
            "ball",
            (0.155 * sign, foot_height, 0.089 + 0.126 * sign * stride),
            (0.128, 0.104, 0.164),
            dark,
            rotation(pitch=0.23 * stride * sign),
            1,
        )
        raised = joy or (wave and sign == 1)
        lift = 0.178 + 0.062 * sin(10 * t) if raised else -0.093 + 0.045 * stride * sign
        body.add(
            "ball",
            (0.395 * sign, lift, 0.078 - 0.05 * sign * stride),
            (0.105, 0.137, 0.103),
            main,
            rotation(roll=sign * (0.58 if raised else -0.48)),
            1,
        )
    face(
        body.group((0, 0, 0), rotation(pitch=-pitch)),
        blush,
        (t * 1.06 + 0.6 + 0.37 * actor["is_oni"]) % 3.52 < 0.105 or frozen or counting,
        joy,
        scared,
    )
    accessory(body, actor, idx, main, dark, sway)
    if actor["carrying"]:
        flag(
            obj,
            (0.33, 0.54, -0.14),
            "peach" if actor["team"] == "mint" else "mint",
            yaw=0.15 * bob,
            scale=0.95,
        )
    if actor["shield"] or actor.get("has_doll"):
        obj.add("ring", (0, 0.06, 0), (0.53, 0.024, 0.53), "FFF3A0", material=3)
    if frozen:
        obj.add("block", (0, 0.115, 0), (0.48, 0.15, 0.46), "77DEFB")
        for i in (-1, 0, 1):
            obj.add(
                "horn",
                (i * 0.31, 0.238, 0.28),
                (0.14, 0.175 + abs(i) * 0.07, 0.115),
                "CEFCFF",
                rotation(roll=-i * 0.43),
                1,
            )
        obj.add("star", (0.28, 1.05, 0), (0.13, 0.13, 0.06), "F4FFFF")
