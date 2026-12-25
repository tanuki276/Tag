"""Rules advertised by the CLI, used for both simulation and commentary."""

from dataclasses import dataclass


@dataclass(frozen=True)
class Mode:
    title: str
    objective: str
    size: int
    turns: int
    runners: int
    hunters: int
    showcase_seed: int


MODES = {
    "tag": Mode("鬼ごっこ", "最後までひとりでも逃げきろう", 15, 81, 5, 2, 42),
    "hide_and_seek": Mode("かくれんぼ", "物かげに隠れて、見つからずに残ろう", 15, 56, 5, 2, 0),
    "maze": Mode("迷路レース", "迷路を抜けて、いちばんにゴール！", 17, 130, 4, 0, 68),
    "escape": Mode("カギ集め脱出", "カギを集めて、過半数で脱出しよう", 15, 95, 5, 2, 23),
    "freeze_tag": Mode("氷鬼", "凍った仲間にタッチして助けよう", 15, 62, 5, 2, 54),
    "infection": Mode("増やし鬼", "タッチされると鬼の仲間に！", 15, 75, 6, 1, 46),
    "treasure": Mode("星あつめ", "金色の星をいちばん多く集めよう", 15, 85, 5, 0, 59),
    "capture_the_flag": Mode("旗取り合戦", "相手の旗を自分の陣地に持ち帰ろう", 15, 95, 6, 0, 21),
    "territory": Mode("陣取り合戦", "走って床を塗り、自分の色を広げよう", 15, 55, 6, 0, 18),
    "snowball": Mode("雪合戦", "壁を使って雪玉をかわし、先に12点！", 15, 70, 6, 0, 23),
    "red_light": Mode("だるまさんがころんだ", "鬼が見ている間はピタッと止まろう", 17, 70, 5, 1, 66),
    "last_tile": Mode("足場サバイバル", "沈む床を飛び移り、最後まで残ろう", 13, 60, 4, 0, 28),
}

TEAM_MODES = {"territory", "capture_the_flag", "snowball"}
TEAMS = ("mint", "peach")


def opponent(team):
    return TEAMS[1] if team == TEAMS[0] else TEAMS[0]
