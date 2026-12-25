"""Play once, then render, inspect or export the exact same match."""

import json
from dataclasses import dataclass
from pathlib import Path

import numpy as np

from pkg.analysis.evaluator import SimulationEvaluator
from pkg.engine.core import SimulationCore
from pkg.engine.modes import MODES
from pkg.factory.generator import WorldGenerator
from pkg.schema.models import StepResult
from pkg.settings import settings


@dataclass
class Frame:
    result: StepResult
    items: dict
    exit_open: bool
    territory: dict
    flags: dict

    @classmethod
    def capture(cls, state, result):
        return cls(
            result,
            {p: e.kind for p, e in state.grid_items.items()},
            state.exit_open,
            state.territory.copy(),
            state.flags.copy(),
        )

    @property
    def actors(self):
        return self.result.snapshot


@dataclass
class Replay:
    mode: str
    seed: int
    config: dict
    grid: np.ndarray
    bases: dict
    frames: list[Frame]
    report: dict

    @property
    def turns(self):
        return len(self.frames) - 1

    @classmethod
    def load(cls, path):
        """Restore recorded moves directly, even if the AI or local presets change."""
        data = json.loads(Path(path).read_text(encoding="utf-8"))
        if not isinstance(data, dict) or data.get("version") != 1 or data.get("mode") not in MODES:
            raise ValueError("Unsupported replay format or mode")
        grid = np.asarray(data["grid"], dtype=np.int8)
        if grid.ndim != 2 or grid.shape[0] != grid.shape[1] or not len(grid):
            raise ValueError("Invalid replay board")
        frames = []
        for turn, raw in enumerate(data["frames"]):
            step = StepResult.model_validate(raw["step"])
            if step.turn != turn or not step.snapshot:
                raise ValueError("Missing turn or cast in replay")
            # Snapshot extras and metadata are intentionally open-ended, so
            # restore their coordinates alongside the typed Action paths.
            for actor in step.snapshot.values():
                actor["pos"] = tuple(actor["pos"])
            for action in step.actions.values():
                if "_aim" in action.status_update:
                    action.status_update["_aim"] = tuple(action.status_update["_aim"])
            for intent in step.intents.values():
                for field in ("via", "goal"):
                    if intent.metadata.get(field) is not None:
                        intent.metadata[field] = tuple(intent.metadata[field])
            frames.append(
                Frame(
                    step,
                    {(y, x): kind for y, x, kind in raw["items"]},
                    raw["exit_open"],
                    {(y, x): team for y, x, team in raw["territory"]},
                    raw["flags"],
                )
            )
        if len(frames) < 2 or not frames[-1].result.is_terminal:
            raise ValueError("Incomplete replay")
        bases = {team: tuple(pos) for team, pos in data["bases"].items()}
        return cls(data["mode"], data["seed"], data["config"], grid, bases, frames, data["report"])

    def save(self, path):
        """JSON includes every actual step, event and decision, without hidden key identities."""
        data = {
            "version": 1,
            "mode": self.mode,
            "seed": self.seed,
            "config": self.config,
            "grid": self.grid.tolist(),
            "bases": self.bases,
            "report": self.report,
            "frames": [
                {
                    "step": f.result.model_dump(mode="json"),
                    "exit_open": f.exit_open,
                    "items": [[*p, kind] for p, kind in f.items.items()],
                    "territory": [[*p, team] for p, team in f.territory.items()],
                    "flags": f.flags,
                }
                for f in self.frames
            ],
        }
        Path(path).write_text(
            json.dumps(data, ensure_ascii=False, separators=(",", ":")), encoding="utf-8"
        )


def simulate(mode=None, seed=None, turns=None, balance="balanced"):
    config, learning, generation = settings(mode, seed, turns, balance)
    world = config["world"]
    state = WorldGenerator(world["seed"], generation).build_initial_state(config)
    core = SimulationCore(state, config, learning)
    evaluator = SimulationEvaluator()
    frames = [Frame.capture(state, state.export_step_result({}, {}))]
    while not state.is_terminal:
        result = core.step()
        evaluator.record_step(result)
        frames.append(Frame.capture(state, result))
    return Replay(
        state.mode,
        world["seed"],
        config,
        state.grid,
        state.bases,
        frames,
        evaluator.generate_final_report(),
    )
