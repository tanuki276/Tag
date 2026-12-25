"""Rules for the watching game, breakaway floor, and team snowball match."""

from random import Random

from pkg.engine.pathfinder import manhattan
from pkg.engine.rules import finish_by_score
from pkg.schema.models import Element


def signal(seed, turn):
    """A public warning, then a turn of the head at an unpredictable beat."""
    cycle, beat = divmod(turn, 10)
    if beat < 4:
        return "go"
    stop = Random(f"{seed}/{cycle}/signal").randint(5, 7)
    return "watch" if beat >= stop else "warning"


def red_light(state, actions):
    watcher = next(a for a in state.actor_data.values() if a.is_oni)
    watching = signal(state.config["world"]["seed"], state.turn) == "watch"
    finishers = []
    for actor in state.runners:
        action = actions[actor.a_id]
        if watching and len(action.path) > 1:
            if state.nav.has_los(watcher.pos, actor.pos):
                state.emit("spotted", watcher, actor, actor.pos)
                occupied = {a.pos for a in state.actor_data.values()}
                start = state.starts[actor.a_id]
                actor.pos = min(
                    (p for p in state.nav.cells if p not in occupied),
                    key=state.nav.distances(start).get,
                )
                action.target_pos = actor.pos
                continue
            state.emit("sneak", actor, watcher)
        if manhattan(actor.pos, watcher.pos) == 1:
            state.emit("finish", actor)
            finishers.append(actor.a_id)
    if finishers:
        state.finish(finishers[0] if len(finishers) == 1 else "draw", "REACHED_WATCHER")


def last_tile(state, actions):
    """Every occupied tile sinks. Missing a move, including losing a tie, costs the round."""
    survivors = []
    for actor in state.runners:
        if not actor.active:
            continue
        action = actions[actor.a_id]
        origin = action.path[0]
        state.grid_items[origin] = Element(pos=origin, kind="GAP")
        if actor.pos == origin:
            actor.alive = False
            state.emit("splash", actor)
            action.status_update["alive"] = False
        else:
            actor.score += 1
            survivors.append(actor.a_id)
        state.scores[actor.a_id] = actor.score
    if len(survivors) < 2:
        state.finish(survivors[0] if survivors else "draw", "LAST_STANDING")


def prepare_throw(actor, intent, action, state):
    """A throw occupies the full turn. Validate sight before the other players move."""
    if actor.stun or actor.cooldown or intent.metadata.get("skill_name") != "throw":
        return
    target = intent.target_pos
    reach = min(actor.vision_range, state.config["game_rules"].get("snow_range", 5))
    if 0 < manhattan(actor.pos, target) <= reach and state.nav.has_los(actor.pos, target):
        action.status_update.update(_aim=target, cooldown=3)


def snowball(state, actions):
    """Impact is simultaneous, at the aimed cell, with one point per player hit."""
    occupants = {actor.pos: actor for actor in state.runners}
    hits = set()
    for actor in state.runners:
        aim = actions[actor.a_id].status_update.get("_aim")
        if not aim:
            continue
        target = occupants.get(aim)
        if target and target.team != actor.team and not target.shield and aim not in hits:
            hits.add(aim)
            state.scores[actor.team] += 1
            state.emit("snow_hit", actor, target, aim)
        else:
            state.emit("snow_miss", actor, pos=aim)
    for pos in hits:
        occupants[pos].shield = 3
        occupants[pos].stun = 1
    if (
        max(state.scores.values()) >= state.config["game_rules"].get("snow_target", 12)
        and len(set(state.scores.values())) > 1
    ):
        finish_by_score(state, "SNOWBALL_TARGET")
