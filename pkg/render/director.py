"""Deterministic match clock and broadcast cuts selected from actual game events."""

from dataclasses import dataclass
from math import floor


@dataclass(frozen=True)
class Shot:
    turn: int
    center: tuple
    kind: str
    actor: str


@dataclass(frozen=True)
class Moment:
    seconds: float
    section: str
    elapsed: float
    turn: int
    fraction: float
    shot: Shot | None


EVENT_PRIORITY = {
    "splash": 8,
    "snow_hit": 8,
    "sneak": 5,
    "spotted": 8,
    "cover": 6,
    "score": 10,
    "rescue": 9,
    "unlock": 9,
    "flag": 7,
    "convert": 7,
    "found": 7,
    "shield": 6,
    "tag": 6,
    "freeze": 6,
    "escape": 7,
    "star": 4,
}


def key_shots(replay):
    """Cut to an action for two seconds, with a wide pause between close-ups."""
    candidates = []
    for frame in replay.frames[1:]:
        step = frame.result
        if not 8 <= step.turn <= replay.turns - 4:
            continue
        for event in step.events:
            if event.kind in EVENT_PRIORITY:
                candidates.append(
                    (
                        EVENT_PRIORITY[event.kind],
                        Shot(
                            step.turn,
                            event.pos,
                            event.kind,
                            event.actor,
                        ),
                    )
                )
        for key, intent in step.intents.items():
            tactic = intent.metadata["mode"]
            if tactic in {
                "intercept",
                "flank",
                "maze_route",
                "paint",
                "duck",
                "snow_flank",
                "solid_ground",
            }:
                importance = {"intercept": 5, "flank": 6}.get(tactic, 2)
                candidates.append(
                    (importance, Shot(step.turn, frame.actors[key]["pos"], tactic, key))
                )
    shots = []
    for _, shot in sorted(candidates, key=lambda pair: -pair[0]):
        if all(abs(other.turn - shot.turn) >= 22 for other in shots):
            shots.append(shot)
    return sorted(shots, key=lambda shot: shot.turn)


class Director:
    def __init__(self, replay, fps=24, camera="auto"):
        self.replay = replay
        self.fps = fps
        self.step_frames = max(2, round(fps / 4))
        self.intro = round(fps * 2.25)
        self.ending = self.intro + self.step_frames * replay.turns + round(fps * 0.65)
        self.length = self.ending + round(fps * 2.25)
        self.shots = key_shots(replay) if camera == "auto" else []

    def at(self, index):
        seconds = index / self.fps
        if index < self.intro:
            return Moment(seconds, "intro", seconds, 0, 0, None)
        if index >= self.ending:
            return Moment(
                seconds, "result", (index - self.ending) / self.fps, self.replay.turns, 0, None
            )
        progress = min((index - self.intro) / self.step_frames, self.replay.turns)
        turn = floor(progress)
        shot = next((s for s in self.shots if -5 <= progress - s.turn < 3), None)
        return Moment(seconds, "game", (index - self.intro) / self.fps, turn, progress - turn, shot)
