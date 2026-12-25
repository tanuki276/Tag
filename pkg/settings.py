"""Load a fresh set of options per match, without global random state."""

import secrets
from pathlib import Path

import yaml

from pkg.engine.modes import MODES

SETTINGS = Path(__file__).resolve().parents[1] / "config" / "settings"


def load_config(path):
    with open(path, encoding="utf-8") as handle:
        return yaml.safe_load(handle)


def settings(mode=None, seed=None, turns=None, balance="balanced"):
    config = load_config(SETTINGS / "global_constants.yaml")
    world = config["world"]
    mode = mode or world["mode"]
    preset = MODES[mode]
    world["mode"] = mode
    if mode != "escape":
        world.update(grid_size=preset.size, max_turns=preset.turns)
        config["entities"]["human"].update(count=preset.runners, oracle_count=0)
        config["entities"]["oni"]["count"] = preset.hunters
    if seed is not None:
        world["seed"] = seed
    if world.get("seed") is None:
        world["seed"] = secrets.randbits(32)
    if turns is not None:
        world["max_turns"] = turns
    if world["max_turns"] < 1:
        raise ValueError("max_turns must be positive")
    learning = load_config(SETTINGS / "learning.yaml")
    if balance not in {"balanced", "runners", "hunters"}:
        raise ValueError(f"Unknown balance preset: {balance}")
    if mode == "snowball":
        config["game_rules"].update(snow_target=12, snow_range=5)
    if preset.hunters and mode != "red_light":
        advantage = {"runners": 1, "balanced": 0, "hunters": -1}[balance]
        if mode == "hide_and_seek":
            # Seekers never dash. Use the actual discovery radius to set difficulty.
            rules = config["game_rules"]
            rules["find_range"] = max(1, rules["find_range"] - advantage)
            if turns is None:
                world["max_turns"] -= 4 * advantage
        if mode == "freeze_tag" and advantage > 0:
            config["game_rules"]["rescue_shield_turns"] = 6
        learning["hunters"]["dash_cooldown"] += 2 * advantage
        learning["runners"]["dash_cost"] -= 8 * advantage
        config["entities"]["human"]["vision_range"] += advantage
        config["entities"]["oni"]["vision_range"] -= advantage
    config["balance"] = balance
    return config, learning, load_config(SETTINGS / "generation.yaml")
