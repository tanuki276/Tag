from random import Random

import numpy as np
import pytest

from pkg.engine.mediator import InformationMediator
from pkg.engine.pathfinder import Pathfinder, manhattan
from pkg.engine.resolver import ActionResolver
from pkg.engine.rules import touched
from pkg.engine.state import WorldState
from pkg.entities.agents import FlyBrain
from pkg.entities.humans.human_base import Human
from pkg.entities.onis.oni_base import Oni
from pkg.factory.generator import WorldGenerator
from pkg.schema.models import Action, Intent
from pkg.settings import settings


def arena(walls=(), runner=(3, 3), hunter=(3, 1)):
    config, learning, _ = settings("tag", 11)
    grid = np.zeros((9, 9), dtype=np.int8)
    for p in walls:
        grid[p] = 1
    h, o = Human("H", runner, config), Oni("O", hunter, config, role="BLOCKER")
    state = WorldState(grid, {"H": h, "O": o}, {}, config, (8, 8))
    return h, o, state, InformationMediator(config, learning)


def test_visibility_is_symmetric_and_walls_cannot_be_cut_diagonally():
    h, o, state, mediator = arena([(3, 2)])
    for p in state.nav.cells:
        assert state.nav.has_los(p, h.pos) == state.nav.has_los(h.pos, p)
    assert not state.nav.has_los(h.pos, o.pos)
    assert not state.nav.has_los((2, 2), (3, 3))
    assert state.nav.has_los((2, 2), (2, 3))
    assert not mediator.get_local_views(state)["O"].actors
    assert state.nav.distance(o.pos, h.pos) == 4
    assert state.nav.get_path(o.pos, (3, 2)) == [o.pos]
    assert state.nav.get_path(o.pos, (-1, 2)) == [o.pos]


def test_only_last_sighting_is_shared_and_expires():
    h, o, state, mediator = arena([(3, 2)])
    other = Oni("O2", (2, 3), state.config)
    state.actor_data[other.a_id] = other
    view = mediator.get_local_views(state)["O"]
    assert "H" not in {a.a_id for a in view.actors}
    assert view.memory["actors"]["H"]["pos"] == (3, 3)
    other.alive = False
    h.pos = (3, 5)
    state.turn += 1
    view = mediator.get_local_views(state)["O"]
    assert view.memory["actors"]["H"]["pos"] == (3, 3)
    assert o.decide(view).metadata["mode"] == "investigate"
    state.turn = mediator.learning["hunters"]["memory_turns"] + 1
    view = mediator.get_local_views(state)["O"]
    assert "H" not in view.memory["actors"]
    assert o.decide(view).metadata["mode"] == "patrol"


def test_blocker_cuts_across_a_predicted_escape_but_never_aims_at_a_wall():
    h, o, state, _ = arena([(3, 5)], (3, 3), (1, 6))
    target = o._intercept(state.nav, h.pos, (3, 2), lead=3)
    assert target != h.pos
    assert target in state.nav.neighbors and target != (3, 5)
    assert state.nav.distance(target, h.pos) <= 3
    assert o._intercept(state.nav, h.pos, h.pos, 3) == h.pos


def test_runner_uses_cover_without_committing_to_a_dead_end():
    h, o, state, mediator = arena([(2, 2), (4, 2), (4, 3), (4, 4), (5, 3)], (3, 3), (3, 1))
    intent = h.decide(mediator.get_local_views(state)["H"])
    goal = intent.metadata["goal"]
    assert intent.metadata["mode"] == "break_sight"
    assert not state.nav.has_los(goal, o.pos)
    assert len(state.nav.neighbors[goal]) > 1
    assert state.nav.distance(o.pos, goal) > state.nav.distance(o.pos, h.pos)


def test_resolution_keeps_dash_bends_and_charges_only_real_steps():
    h, o, state, _ = arena([(2, 3)])
    resolver = ActionResolver(state.config)
    intents = {
        "H": Intent(target_pos=(2, 4), metadata={"via": (3, 4), "dash": True}),
        "O": Intent(target_pos=o.pos),
    }
    a = resolver.resolve(intents, state)["H"]
    assert a.path == [(3, 3), (3, 4), (2, 4)]
    assert a.status_update["stamina"] == 64
    h.stamina = 0
    a = resolver.resolve(intents, state)["H"]
    assert a.path == [(3, 3), (3, 4)] and a.status_update["stamina"] == 4
    o.pos = (3, 4)
    intents["O"] = Intent(target_pos=o.pos)
    assert resolver.resolve(intents, state)["H"].path == [h.pos]


def test_touch_checks_swaps_and_longer_dash_paths_without_phantom_collisions():
    h, o, _, _ = arena(runner=(3, 4), hunter=(3, 1))
    assert touched(
        h,
        o,
        {
            "H": Action(target_pos=h.pos, path=[(3, 2), (3, 3), (3, 4)]),
            "O": Action(target_pos=o.pos, path=[(3, 3), (3, 2), (3, 1)]),
        },
    )
    assert not touched(
        h,
        o,
        {
            "H": Action(target_pos=h.pos, path=[(3, 2), (3, 3), (3, 4)]),
            "O": Action(target_pos=o.pos, path=[(3, 1)]),
        },
    )


def test_all_contested_moves_respect_occupancy_and_no_partial_pushes():
    _, _, state, _ = arena(runner=(2, 3), hunter=(2, 1))
    state.actor_data["H2"] = Human("H2", (2, 2), state.config)
    intents = {
        "O": Intent(target_pos=(2, 2)),
        "H2": Intent(target_pos=(2, 3)),
        "H": Intent(target_pos=(2, 3)),
    }
    resolved = ActionResolver(state.config).resolve(intents, state)
    assert all(a.target_pos == state.actor_data[k].pos for k, a in resolved.items())
    intents["H"] = Intent(target_pos=(2, 4))
    resolved = ActionResolver(state.config).resolve(intents, state)
    assert all(manhattan(a.target_pos, state.actor_data[k].pos) == 1 for k, a in resolved.items())


def test_brain_arousal_is_bounded_and_decays_after_an_approach():
    brain = FlyBrain()
    for d in (9, 4, 2, 1):
        brain.observe((1, 1), d, 5)
    assert 0.8 < brain.alarm <= 1
    for _ in range(10):
        brain.observe((1, 1), 10, 5)
    assert 0 <= brain.alarm < 0.01
    choice = brain.steer((1, 1), {(1, 2): 1.0, (1, 0): 1.0}, Random(4), {"noise": 0})
    assert choice == (1, 2)
    assert brain.heading[(0, 1)] > 0
    assert brain.steer((1, 1), {(1, 0): 1.0, (1, 2): 1.0}, Random(5), {"noise": 0}) == choice


def test_generator_rejects_impossible_games_and_invalid_seeds_do_not_leak():
    cfg, _, gen = settings("escape", seed=47)
    cfg["game_rules"]["total_keys_spawned"] = 0
    with pytest.raises(ValueError, match="keys"):
        WorldGenerator(47, gen).build_initial_state(cfg)
    cfg, _, gen = settings("treasure")
    cfg["world"]["grid_size"] = 10
    with pytest.raises(ValueError, match="odd"):
        WorldGenerator(47, gen).build_initial_state(cfg)


def test_cover_events_require_a_real_loss_of_sight_behind_an_obstacle():
    from pkg.replay import simulate

    replay = simulate("tag", 42)
    nav = Pathfinder(replay.grid)
    assert replay.report["events"]["cover"] > 0
    for prev, nxt in zip(replay.frames, replay.frames[1:], strict=False):
        for event in nxt.result.events:
            if event.kind != "cover":
                continue
            prev_hunter = prev.actors[event.target]["pos"]
            assert nav.has_los(prev.actors[event.actor]["pos"], prev_hunter)
            assert not nav.has_los(nxt.actors[event.actor]["pos"], prev_hunter)
            assert not nav.has_los(nxt.actors[event.actor]["pos"], nxt.actors[event.target]["pos"])


def test_flag_convoy_does_not_permanently_pin_its_own_raider():
    from pkg.replay import simulate

    for seed in (36, 47, 53, 73):
        r = simulate("capture_the_flag", seed)
        assert max(a["blocked_turns"] for f in r.frames for a in f.actors.values()) < 12
        assert r.report["events"]["flag"] >= 1
