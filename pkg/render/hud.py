"""Japanese title cards, score and live commentary based on committed events."""

from functools import lru_cache
from io import BytesIO
from math import cos, pi, sin
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

from pkg.engine.modes import MODES, TEAM_MODES
from pkg.engine.playground import signal
from pkg.render.characters import colors, mascot_name

INK = "#292949"
MILK = "#FFFFF5"
YELLOW = "#FFDE50"
CORAL = "#FF715E"
FONT = (Path(__file__).with_name("assets") / "ParkJP-Bold.otf").read_bytes()
EVENTS = {
    "snow_hit": "雪玉が当たった！",
    "spotted": "見つかった！ スタートへ",
    "splash": "足場が沈んだ！",
    "sneak": "物かげをこっそり前進！",
    "star": "星をゲット！",
    "key": "カギを発見！",
    "identified": "本物のカギだ！",
    "decoy": "にせものだった！",
    "doll": "お守りゲット！",
    "mp_potion": "魔力回復！",
    "tag": "タッチ！",
    "convert": "鬼が増えた！",
    "rescue": "仲間を救出！",
    "freeze": "カチコチ！",
    "found": "見つけた！",
    "unlock": "出口が開いた！",
    "escape": "脱出成功！",
    "shield": "お守りで回避！",
    "score": "旗を持ち帰った！",
    "flag": "旗を取った！",
    "defend": "ガード成功！",
    "finish": "ゴール！",
    "negative_chain_reaction": "鬼をスローに！",
    "asclepius": "仲間を加速！",
}
TACTICS = {
    "duck": "壁に隠れて次の一投へ",
    "snow_flank": "射程に近づく",
    "solid_ground": "広い足場を探す",
    "intercept": "通り道に先回り",
    "flank": "角を回り込む",
    "rescue": "救出に向かう",
    "investigate": "最後に見た場所へ",
    "return_flag": "旗を持って帰ろう",
    "maze_route": "ゴールへの道を探す",
    "seek_cover": "隠れ場所を探す",
    "paint": "まだ塗っていない床へ",
    "guard": "自陣を守る",
    "escort": "仲間を護衛",
    "search": "物かげをチェック",
    "chase": "追いかける",
    "raid": "相手の旗を狙う",
}


@lru_cache(maxsize=64)
def font(size):
    return ImageFont.truetype(BytesIO(FONT), size)


def standing(replay, frame):
    players = [p for p in frame.actors.values() if not p["is_oni"]]
    active = sum(p["alive"] and not p["escaped"] and not p["frozen"] for p in players)
    scores = frame.result.scores
    mode = replay.mode
    if mode == "red_light":
        return {
            "go": "青　進もう！",
            "warning": "黄　そろそろ止まろう",
            "watch": "赤　鬼が見ているよ",
        }[signal(replay.seed, frame.result.turn)]
    if mode == "last_tile":
        return f"残り  {active} 人     沈んだ床  {len(frame.items)} 枚"
    if mode in TEAM_MODES:
        return f"ミント  {scores['mint']}    ×    {scores['peach']}  ピーチ"
    if mode == "escape":
        keys = sum(p["keys_identified"] for p in players)
        needed = replay.config["game_rules"]["num_keys_needed"]
        escaped = sum(p["escaped"] for p in players)
        return f"カギ  {min(keys, needed)} / {needed}     脱出  {escaped} 人"
    if mode == "treasure":
        leader = max(players, key=lambda a: a["score"])
        if leader["score"]:
            return f"トップ  {mascot_name(leader, True)}   ★ {leader['score']}"
        return f"星  {len(frame.items)} 個"
    if mode == "maze":
        return "緑のゲートがゴール！"
    if mode == "hide_and_seek":
        left = replay.config["game_rules"]["hide_turns"] - frame.result.turn
        return f"隠れる時間    {left}" if left > 0 else f"隠れている子   {active} 人"
    if mode == "freeze_tag":
        return f"動ける子  {active} 人   氷  {len(players) - active} 人"
    return f"逃げる子  {active} 人   鬼  {len(frame.actors) - len(players)} 人"


def winner_text(replay):
    winner = replay.report["winner"]
    if winner in replay.frames[-1].actors:
        return mascot_name(replay.frames[-1].actors[winner], True) + "の勝ち！"
    if replay.mode == "escape" and winner == "runners":
        return "脱出成功！"
    return {
        "mint": "ミントの勝ち！",
        "peach": "ピーチの勝ち！",
        "draw": "引き分け！",
        "hunters": "鬼の勝ち！",
        "runners": "逃げきった！",
    }[winner]


def result_text(replay):
    frame = replay.frames[-1]
    mode = replay.mode
    if mode == "red_light":
        return f"鬼に見つかった回数  {replay.report['events'].get('spotted', 0)} 回"
    if mode == "maze":
        return (
            f"{replay.turns} ターンでゴール！" if replay.report["winner"] != "draw" else "時間切れ"
        )
    if mode == "treasure":
        return f"最高記録   ★ {max(frame.result.scores.values())} 個"
    if mode == "freeze_tag":
        return f"凍った回数  {replay.report['events'].get('freeze', 0)}    救出  {replay.report['events'].get('rescue', 0)} 回"
    return standing(replay, frame)


def commentary(replay, moment):
    """A short-lived callout. A result must never be announced in advance."""
    for i in range(moment.turn, max(0, moment.turn - 4), -1):
        for event in reversed(replay.frames[i].result.events):
            if event.kind in EVENTS:
                return EVENTS[event.kind], True
    for i in range(moment.turn, max(0, moment.turn - 3), -1):
        if any(e.kind == "cover" for e in replay.frames[i].result.events):
            return "壁で視線を切った！", False
    if moment.shot and moment.shot.kind in TACTICS:
        return TACTICS[moment.shot.kind], False
    for i in range(moment.turn, max(0, moment.turn - 3), -1):
        for intent in replay.frames[i].result.intents.values():
            mode = intent.metadata.get("mode")
            if mode in {"intercept", "flank", "rescue", "return_flag", "escort"}:
                return TACTICS[mode], False
    return "", False


class Canvas:
    """Draw on a high resolution layer, then composite at the output size."""

    def __init__(self, width, height):
        self.is_game = False
        self.scale = max(1.0, width * 2 / 1280)
        self.size = (width, height)
        self.image = Image.new("RGBA", (self.px(1280), self.px(720)))
        self.draw = ImageDraw.Draw(self.image)

    def px(self, n):
        return round(self.scale * n)

    def coords(self, *values):
        return tuple(self.px(n) for n in values)

    def rect(self, x, y, w, h, fill, r=20, outline=None, stroke=1):
        self.draw.rounded_rectangle(
            self.coords(x, y, x + w, y + h), self.px(r), fill, outline, self.px(stroke)
        )

    def text(self, x, y, label, size, color, stroke=0, edge=None, anchor="mm"):
        self.draw.text(
            self.coords(x, y),
            label,
            font=font(self.px(size)),
            fill=color,
            anchor=anchor,
            stroke_width=self.px(stroke),
            stroke_fill=edge,
        )

    def title(self, x, y, label, size):
        line = size * 0.105
        self.text(x, y + size * 0.087, label, size, INK, line * 1.7, "#24406265")
        self.text(x, y + size * 0.04, label, size, INK, line * 1.52, MILK)
        self.text(x, y + size * 0.036, label, size, INK, line * 1.12, INK)
        self.text(x, y, label, size, YELLOW, line * 0.82, INK)
        self.text(x, y - size * 0.034, label, size, MILK, line * 0.16, MILK)

    def spark(self, x, y, radius, color):
        points = []
        for i in range(8):
            a = i * pi / 4
            r = radius * (0.36 if i % 2 else 1)
            points.append(self.coords(x + sin(a) * r, y + cos(a) * r))
        self.draw.polygon(points, color)

    def finish(self):
        # Empty centre of the board needs no filtering. Downsample only the four corners.
        if self.is_game:
            output = Image.new("RGBA", self.size)
            for left, top, right, bottom in (
                (0, 0, 400, 140),
                (1100, 0, 1280, 130),
                (0, 610, 490, 720),
                (1060, 510, 1280, 720),
            ):
                region = self.image.crop(self.coords(left, top, right, bottom))
                if region.getbbox():
                    x, y, w, h = (
                        round(n * self.size[0] / 1280)
                        for n in (left, top, right - left, bottom - top)
                    )
                    output.paste(region.resize((w, h), Image.Resampling.LANCZOS), (x, y))
            return output
        return self.image.resize(self.size, Image.Resampling.LANCZOS)


class Overlay:
    def __init__(self, replay, width, height):
        self.replay = replay
        self.size = (width, height)
        self.cached = None
        self.key = None

    def apply(self, image, moment):
        key = (moment.section, moment.turn, moment.shot)
        if key != self.key:
            canvas = Canvas(*self.size)
            canvas.is_game = moment.section == "game"
            if canvas.is_game:
                self.game(canvas, moment)
            else:
                self.card(canvas, moment.section == "result")
            self.key = key
            self.cached = canvas.finish()
        image.paste(self.cached, mask=self.cached)
        return image

    def card(self, c, final):
        replay = self.replay
        mode = MODES[replay.mode]
        title = winner_text(replay) if final else mode.title
        sub = result_text(replay) if final else mode.objective
        top = f"{mode.title}  結果発表" if final else "ころまるパーク"
        x = 310
        w = 28 * len(top) + 78
        c.rect(x - w / 2, 198, w, 61, INK, 31, MILK, 4)
        c.text(x, 224, top, 27, YELLOW, 0.45, YELLOW)
        c.spark(x - w / 2 + 24, 228, 9, MILK)
        c.spark(x + w / 2 - 24, 228, 9, MILK)
        c.title(x, 322, title, min(96, 468 / len(title)))
        w = min(535, len(sub) * 24 + 54)
        c.rect(x - w / 2, 431, w, 62, "#42384850", 30)
        c.rect(x - w / 2, 425, w, 62, MILK, 30, INK, 3)
        c.text(x, 452, sub, min(24, 482 / len(sub)), INK)
        for dx, dy, size in ((-249, 247, 19), (249, 381, 19), (-206, 392, 11), (209, 205, 12)):
            c.spark(x + dx, dy, size + 5, MILK)
            c.spark(x + dx, dy, size, YELLOW)

    def game(self, c, moment):
        replay = self.replay
        frame = replay.frames[moment.turn]
        label = MODES[replay.mode].title
        size = min(40, 241 / len(label))
        c.title(31 + len(label) * size / 2, 40, label, size)
        text = standing(replay, frame)
        w = font(c.px(19)).getlength(text) / c.scale + 38
        bg = "#272945ED"
        if replay.mode == "red_light":
            bg = {"go": "#017556", "warning": "#955C04", "watch": "#BF3346"}[
                signal(replay.seed, moment.turn)
            ]
        c.rect(24, 83, w, 42, bg, 22, MILK, 2.5)
        c.text(24 + w / 2, 101, text, 19, MILK)
        limit = replay.config["world"]["max_turns"]
        left = limit - moment.turn
        c.rect(1114, 22, 142, 91, "#272945F2", 24, MILK, 3)
        c.text(1185, 42, "のこりターン", 15, MILK)
        c.text(1185, 73, str(left), 33, CORAL if left <= 10 else YELLOW, 0.55)
        c.rect(1134, 94, 102, 6, "#676E8B", 3)
        if left:
            c.rect(1134, 94, 102 * left / limit, 6, CORAL if left <= 10 else "#64ECBE", 3)
        text, event = commentary(replay, moment)
        if text:
            w = len(text) * 24 + 75
            c.rect(26, 637, w, 59, "#27294553", 29)
            c.rect(26, 632, w, 59, YELLOW if event else MILK, 29, INK, 3)
            c.spark(56, 661, 15, CORAL if event else "#17B197")
            c.text(83, 659, text, 24, INK, 0.3, INK, "lm")
        if moment.shot:
            self.minimap(c, frame, moment.shot)

    def minimap(self, c, frame, shot):
        grid = self.replay.grid
        size = len(grid)
        k = 152 / size
        x0, y0 = 1091, 531
        c.rect(x0 - 9, y0 - 9, 170, 170, "#242847E7", 22, MILK, 3)
        for y in range(1, size - 1):
            for x in range(1, size - 1):
                if grid[y, x] or frame.items.get((y, x)) == "GAP":
                    c.rect(x0 + x * k, y0 + y * k, k - 0.45, k - 0.45, "#666F8A", 1)
        y, x = shot.center
        left, right = max(0, x - 3), min(size, x + 4)
        top, bottom = max(0, y - 2), min(size, y + 3)
        c.rect(
            x0 + left * k,
            y0 + top * k,
            (right - left) * k,
            (bottom - top) * k,
            None,
            4,
            YELLOW,
            1.4,
        )
        for actor in frame.actors.values():
            if actor["escaped"] or not actor["alive"]:
                continue
            y, x = actor["pos"]
            c.rect(
                x0 + x * k - 1, y0 + y * k - 1, k + 2, k + 2, "#" + colors(actor)[0], 8, MILK, 1.3
            )
