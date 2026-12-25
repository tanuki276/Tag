"""Match invariants and the distinguishing win conditions of every game."""

import json
from collections import Counter

import numpy as np
import pytest

from pkg.engine.core import SimulationCore
from pkg.engine.mediator import InformationMediator
from pkg.engine.modes import MODES
from pkg.engine.pathfinder import Pathfinder
from pkg.engine.resolver import ActionResolver
from pkg.engine.state import WorldState
from pkg.entities.humans.human_base import Human
from pkg.entities.onis.oni_base import Oni
from pkg.factory.generator import WorldGenerator
from pkg.replay import simulate
from pkg.schema.models import ActionType, Element, Intent
from pkg.settings import settings


def match(mode, positions, walls=()):
    cfg, learning, _ = settings(mode, seed=12)
    grid = np.zeros((9, 9), dtype=int)
    for p in walls:
        grid[p] = 1
    actors = {
        name: (Oni if name.startswith("O") else Human)(name, p, cfg)
        for name, p in positions.items()
    }
    state = WorldState(grid, actors, {}, cfg, (7, 7), bases={"mint": (4, 1), "peach": (4, 7)})
    return state, learning


def move(state, **steps):
    intents = {
        k: Intent(
            target_pos=steps.get(k, a.pos),
            action_type=ActionType.MOVE if k in steps else ActionType.STAY,
        )
        for k, a in state.actor_data.items()
        if a.active
    }
    actions = ActionResolver(state.config).resolve(intents, state)
    state.apply(actions)
    return actions


@pytest.mark.parametrize("mode", MODES)
@pytest.mark.parametrize("seed", [0, 42])
def test_full_match_has_connected_board_and_no_invalid_positions(mode, seed):
    replay = simulate(mode, seed)
    nav = Pathfinder(replay.grid)
    assert len(nav.distances(nav.cells[0])) == len(nav.cells)
    assert 0 < replay.turns <= replay.config["world"]["max_turns"]
    assert replay.report["winner"] and replay.report["termination_reason"]
    assert not any(f.result.is_terminal for f in replay.frames[:-1])
    assert replay.frames[-1].result.is_terminal
    for frame in replay.frames:
        active = [a["pos"] for a in frame.actors.values() if a["alive"] and not a["escaped"]]
        assert len(set(active)) == len(active)
        assert all(nav.grid[p] == 0 for p in active)
        assert all(0 <= a["stamina"] <= 100 for a in frame.actors.values())
        for key, action in frame.result.actions.items():
            assert 1 <= len(action.path) <= 3
            assert action.path[0] == replay.frames[frame.result.turn - 1].actors[key]["pos"]
            assert all(
                q in nav.neighbors[p] for p, q in zip(action.path, action.path[1:], strict=False)
            )
            assert action.target_pos == frame.actors[key]["pos"]
            if action.path[-1] != action.target_pos:
                reset = {"capture_the_flag": "defend", "red_light": "spotted"}
                assert mode in reset
                assert any(
                    e.kind == reset[mode] and e.target == key and e.pos == action.path[-1]
                    for e in frame.result.events
                )


def test_same_seed_replays_are_isolated_and_serializable(tmp_path):
    one = simulate("tag", 123)
    simulate("infection", 24)
    two = simulate("tag", 123)
    one.save(tmp_path / "a.json")
    two.save(tmp_path / "b.json")
    assert (tmp_path / "a.json").read_bytes() == (tmp_path / "b.json").read_bytes()
    data = json.loads((tmp_path / "a.json").read_bytes())
    assert len(data["frames"]) == one.turns + 1
    assert data["frames"][0]["step"]["turn"] == 0
    assert data["frames"][-1]["step"]["winner"] == data["report"]["winner"]
    assert not np.array_equal(one.grid, simulate("tag", 124).grid)


def test_hiding_phase_seals_seeker_memory_then_walls_still_count():
    state, learning = match("hide_and_seek", {"H": (3, 3), "O": (3, 1)}, [(3, 2)])
    state.config["game_rules"]["hide_turns"] = 2
    seeker = state.actor_data["O"]
    core = SimulationCore(state, state.config, learning)
    for _ in range(2):
        result = core.step()
        assert result.intents["O"].metadata["mode"] == "count"
        assert seeker.pos == (3, 1) and not seeker.memory.seen_actors
    assert not state.hiding
    runner = state.actor_data["H"]
    runner.pos = (3, 3)
    assert runner.decide(core.mediator.get_local_views(state)["H"]).action_type == ActionType.STAY
    move(state)
    assert runner.active
    seeker.pos = (2, 3)
    move(state)
    assert not runner.active and state.termination_reason == "ALL_FOUND"


def test_seeker_cannot_peek_during_count_even_in_clear_view():
    state, learning = match("hide_and_seek", {"H": (3, 2), "O": (3, 1)})
    view = InformationMediator(state.config, learning).get_local_views(state)["O"]
    assert not view.actors and not view.memory["actors"]
    move(state)
    assert state.actor_data["H"].active


def test_tag_adjacency_and_last_turn_survival():
    state, _ = match("tag", {"H": (2, 2), "O": (1, 1)})
    move(state)
    assert not state.is_terminal  # Diagonal is not a touch.
    move(state, O=(1, 2))
    assert state.winner == "hunters" and state.events[0].kind == "tag"
    state, learning = match("tag", {"H": (2, 2), "O": (6, 6)})
    state.max_turns = 1
    move(state)
    assert state.winner == "runners"
    with pytest.raises(RuntimeError):
        SimulationCore(state, state.config, learning).step()


def test_freeze_requires_an_unfrozen_neighbor_on_a_later_turn():
    state, _ = match("freeze_tag", {"H": (3, 4), "B": (3, 5), "O": (3, 3)})
    move(state)
    assert state.actor_data["H"].frozen and not state.is_terminal
    move(state)
    assert not state.actor_data["H"].frozen and state.actor_data["H"].shield > 0
    assert [e.kind for e in state.events] == ["rescue"]
    move(state)
    assert not state.actor_data["H"].frozen
    state, _ = match("freeze_tag", {"H": (3, 4), "O": (3, 3)})
    move(state)
    assert state.termination_reason == "ALL_FROZEN"


def test_infection_changes_role_without_a_same_turn_chain():
    state, _ = match("infection", {"H": (3, 4), "B": (3, 5), "O": (3, 3)})
    move(state)
    assert isinstance(state.actor_data["H"], Oni)
    assert not state.actor_data["B"].is_oni and not state.is_terminal
    for _ in range(3):
        if not state.is_terminal:
            move(state)
    assert state.winner == "hunters" and state.termination_reason == "ALL_CONVERTED"


def test_real_key_identification_is_delayed_and_decoys_are_indistinguishable():
    state, learning = match("escape", {"H": (2, 1)})
    state.config["game_rules"].update(identify_time=2, num_keys_needed=1)
    for col in [2, 3]:
        state.grid_items[2, col] = Element(pos=(2, col), kind="KEY", properties={"real": col == 3})
    view = InformationMediator(state.config, learning).get_local_views(state)["H"]
    assert all(not item.properties for item in view.elements)
    move(state, H=(2, 2))
    move(state, H=(2, 3))
    assert not state.grid_items and not state.exit_open
    move(state)
    assert not state.exit_open and state.events[0].kind == "decoy"
    move(state)
    assert state.exit_open
    assert [e.kind for e in state.events] == ["identified", "unlock"]


def test_doll_absorbs_one_tag_and_majority_determines_escape_winner():
    state, _ = match("escape", {"H": (1, 1), "O": (1, 2), "B": (4, 5), "C": (6, 7)})
    state.actor_data["H"].has_doll = True
    move(state)
    assert state.actor_data["H"].active and not state.actor_data["H"].has_doll
    assert state.events[0].kind == "shield"
    state.actor_data["B"].escaped = True
    assert state.escape_winner() == "hunters"
    state.actor_data["C"].escaped = True
    assert state.escape_winner() == "runners"


def test_maze_uses_corridors_no_hunters_and_first_finish_wins():
    replay = simulate("maze", 42)
    initial = replay.frames[0]
    assert not any(a["is_oni"] for a in initial.actors.values())
    assert list(initial.items.values()) == ["EXIT"]
    assert replay.grid.mean() > 0.45
    assert replay.report["termination_reason"] == "MAZE_FINISHED"
    assert replay.frames[-1].actors[replay.report["winner"]]["pos"] == next(iter(initial.items))


def test_star_scores_are_conserved_and_ties_are_explicit():
    replay = simulate("treasure", 42)
    total = len(replay.frames[0].items)
    for frame in replay.frames:
        assert sum(frame.result.scores.values()) + len(frame.items) == total
    state, _ = match("treasure", {"A": (1, 2), "B": (1, 3)})
    for pos in [(1, 2), (1, 3)]:
        state.grid_items[pos] = Element(pos=pos, kind="STAR")
    move(state)
    assert state.scores == {"A": 1, "B": 1} and state.winner == "draw"


def test_flag_must_return_home_and_can_be_recovered_by_guard():
    state, _ = match("capture_the_flag", {"A": (4, 7), "B": (4, 5)})
    a, b = state.actor_data.values()
    a.team, b.team, b.role = "mint", "peach", "GUARD"
    state.config["game_rules"]["flag_target"] = 1
    move(state)
    assert a.carrying and state.flags["peach"] == "A"
    a.shield = 0
    move(state, B=(4, 6))
    assert a.pos == (4, 1) and not a.carrying and state.flags["peach"] is None
    assert state.scores["mint"] == 0 and not state.is_terminal
    a.stun, a.pos, b.pos = 0, (4, 7), (1, 7)
    move(state)
    for col in range(6, 0, -1):
        move(state, A=(4, col))
    assert state.winner == "mint" and state.scores["mint"] == 1


def test_territory_repainting_transfers_a_point_and_teams_start_mirrored():
    cfg, _, generation = settings("territory")
    state = WorldGenerator(52, generation).build_initial_state(cfg)
    assert np.array_equal(state.grid, state.grid[:, ::-1])
    assert state.scores == {"mint": 3, "peach": 3}
    a = state.actor_data["H00"]
    p = next(p for p in state.nav.neighbors[a.pos] if p not in state.territory)
    state.territory[p] = "peach"
    move(state, H00=p)
    assert state.territory[p] == "mint"
    assert state.scores == Counter(state.territory.values())
    assert state.scores["mint"] == 4 and state.scores["peach"] == 3


@pytest.mark.parametrize("mode", MODES)
def test_archived_replay_roundtrip_preserves_every_move(mode, tmp_path):
    from pkg.replay import Replay

    match = simulate(mode, MODES[mode].showcase_seed)
    path = tmp_path / "game.json"
    match.save(path)
    restored = Replay.load(path)
    assert np.array_equal(restored.grid, match.grid)
    assert restored.frames == match.frames and restored.bases == match.bases
    assert restored.report == match.report
    assert len(restored.frames) == match.turns + 1
    restored.save(tmp_path / "copy.json")
    assert (tmp_path / "copy.json").read_bytes() == path.read_bytes()


def test_invalid_or_incomplete_replay_is_rejected(tmp_path):
    from pkg.replay import Replay

    path = tmp_path / "test.json"
    path.write_text('{"version":2}')
    with pytest.raises(ValueError, match="Unsupported"):
        Replay.load(path)
    simulate("maze", 42, turns=4).save(path)
    data = json.loads(path.read_text(encoding="utf-8"))
    data["frames"].pop()
    path.write_text(json.dumps(data))
    with pytest.raises(ValueError, match="Incomplete"):
        Replay.load(path)


def test_balance_changes_actual_rules_and_respects_custom_limits():
    runner, runners, _ = settings("tag", balance="runners")
    hunter, hunters, _ = settings("tag", balance="hunters")
    assert runner["entities"]["human"]["vision_range"] > hunter["entities"]["human"]["vision_range"]
    assert runners["runners"]["dash_cost"] < hunters["runners"]["dash_cost"]
    assert runners["hunters"]["dash_cooldown"] > hunters["hunters"]["dash_cooldown"]
    for option, radius in (("runners", 2), ("balanced", 3), ("hunters", 4)):
        config, _, _ = settings("hide_and_seek", balance=option, turns=44)
        assert config["game_rules"]["find_range"] == radius
        assert config["world"]["max_turns"] == 44
    a = simulate("territory", seed=79, balance="hunters")
    b = simulate("territory", seed=79, balance="runners")
    assert a.frames == b.frames
    with pytest.raises(ValueError, match="balance"):
        settings("tag", balance="invalid")


def test_red_light_only_resets_moving_players_the_watcher_can_see():
    state, learning = match(
        "red_light", {"O": (1, 4), "A": (7, 4), "B": (7, 1), "C": (5, 6)}, [(2, 3)]
    )
    assert not InformationMediator(state.config, learning).get_local_views(state)["O"].actors
    state.turn = 7  # The light is red for beats seven, eight and nine.
    actions = move(state, A=(6, 4), B=(6, 1))
    assert not state.nav.has_los((1, 4), (6, 1))
    assert state.actor_data["A"].pos == (7, 4)
    assert actions["A"].path[-1] == (6, 4)
    assert actions["A"].target_pos == (7, 4)
    assert state.actor_data["B"].pos == (6, 1) and state.actor_data["C"].pos == (5, 6)
    assert [(e.kind, e.target) for e in state.events] == [("spotted", "A"), ("sneak", "O")]
    state.turn = 10
    state.actor_data["C"].pos = (1, 6)
    move(state, C=(1, 5))
    assert state.winner == "C" and state.termination_reason == "REACHED_WATCHER"


def test_sinking_floor_ignores_vacated_and_lost_tiles_as_move_targets():
    state, _ = match("last_tile", {"A": (3, 1), "B": (3, 2), "C": (4, 5)})
    state.grid_items[(4, 6)] = Element(pos=(4, 6), kind="GAP")
    move(state, A=(3, 2), B=(3, 3), C=(4, 6))
    assert state.winner == "B" and state.termination_reason == "LAST_STANDING"
    assert [a.alive for a in state.runners] == [False, True, False]
    assert set(state.grid_items) == {(3, 1), (3, 2), (4, 5), (4, 6)}


def test_no_survivor_draw_and_gaps_never_reappear():
    state, _ = match("last_tile", {"A": (4, 2), "B": (5, 2)})
    move(state)
    assert state.winner == "draw"
    replay = simulate("last_tile", MODES["last_tile"].showcase_seed)
    for before, after in zip(replay.frames, replay.frames[1:], strict=False):
        occupied = {p["pos"] for p in before.actors.values() if p["alive"]}
        assert set(after.items) == set(before.items) | occupied
        assert all(a["pos"] not in after.items for a in after.actors.values() if a["alive"])


def snow_round(state, **intents):
    actions = ActionResolver(state.config).resolve(intents, state)
    state.apply(actions)
    return actions


def toss(tile):
    return Intent(target_pos=tile, action_type=ActionType.SKILL, metadata={"skill_name": "throw"})


def test_snowball_blocked_by_a_wall_can_be_dodged_and_has_a_cooldown():
    state, _ = match("snowball", {"A": (4, 2), "B": (4, 5)}, [(4, 3)])
    a, b = state.runners
    a.team, b.team = "mint", "peach"
    actions = snow_round(state, A=toss(b.pos), B=b.wait("still"))
    assert "_aim" not in actions["A"].status_update and not state.events
    a.pos = (3, 2)
    b.pos = (3, 5)
    actions = snow_round(state, A=toss(b.pos), B=Intent(target_pos=(2, 5)))
    assert actions["A"].status_update["_aim"] == (3, 5)
    assert state.events[0].kind == "snow_miss" and state.scores["mint"] == 0
    actions = snow_round(state, A=toss(b.pos), B=b.wait("still"))
    assert "_aim" not in actions["A"].status_update and not state.events


def test_snowball_simultaneous_points_and_overtime():
    state, _ = match("snowball", {"A": (4, 2), "B": (4, 5)})
    state.config["game_rules"]["snow_target"] = 1
    a, b = state.runners
    a.team, b.team = "mint", "peach"
    snow_round(state, A=toss(b.pos), B=toss(a.pos))
    assert state.scores == {"mint": 1, "peach": 1} and not state.is_terminal
    for _ in range(3):
        move(state)
    snow_round(state, A=toss(b.pos), B=b.wait("still"))
    assert state.winner == "mint" and state.scores == {"mint": 2, "peach": 1}
    assert state.termination_reason == "SNOWBALL_TARGET"
