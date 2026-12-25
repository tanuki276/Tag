"""Competitors use public terrain and their own observations to play each event."""

from pkg.engine.pathfinder import add, delta, manhattan
from pkg.schema.models import ActionType, Intent, Priority


def red_light(actor, view):
    nav = view.memory["nav"]
    watcher = view.memory["watcher"]
    light = view.memory["signal"]
    occupied = {a.pos for a in view.actors}
    scores = {}
    # Caution varies between players, even when they are side by side.
    risk = light == "warning" and actor.rng.random() < 0.33
    for step in nav.neighbors[actor.pos]:
        if step == watcher or step in occupied:
            continue
        visible = nav.has_los(watcher, step)
        if visible and light != "go" and not risk:
            continue
        gain = nav.distance(actor.pos, watcher) - nav.distance(step, watcher)
        if light != "go" and gain < 0:
            continue
        scores[step] = (
            2.5 * gain
            + (1.8 if not visible and light != "go" else 0)
            - actor.visits.get(step, 0) * 0.3
        )
    if not scores:
        return actor.wait("statue")
    return actor.steer(view, scores, "creep" if light != "go" else "advance", Priority.MOVE_DEFAULT)


def last_tile(actor, view):
    nav = view.memory["nav"]
    rivals = {a.pos for a in view.actors}
    lost = view.memory["gaps"] | rivals | {actor.pos}
    scores = {}
    for step in nav.neighbors[actor.pos]:
        if step in lost:
            continue
        # Count the connected space after the current tile falls. A bridge
        # leading into a tiny pocket is worse than the long route around it.
        queue, seen = [step], {step}
        for p in queue:
            for q in nav.neighbors[p]:
                if q not in lost and q not in seen:
                    queue.append(q)
                    seen.add(q)
        exits = sum(q not in lost for q in nav.neighbors[step])
        contested = any(manhattan(p, step) == 1 for p in rivals)
        scores[step] = 0.28 * len(seen) + 0.9 * exits - 1.4 * contested - 6 * (not exits)
    return actor.steer(view, scores, "solid_ground", Priority.MOVE_DEFAULT)


def snowball(actor, view):
    nav = view.memory["nav"]
    rivals = [a for a in view.actors if a.team != actor.team]
    reach = actor.config["game_rules"].get("snow_range", 5)
    targets = [a for a in rivals if not a.shield and manhattan(a.pos, actor.pos) <= reach]
    if targets and not actor.cooldown:
        target = min(targets, key=lambda a: nav.distance(actor.pos, a.pos) + actor.rng.random())
        aim = target.pos
        previous = view.memory["actors"][target.a_id]["previous"]
        ahead = add(aim, delta(previous, aim))
        if (
            ahead in nav.neighbors[aim]
            and ahead != actor.pos
            and manhattan(actor.pos, ahead) <= reach
            and nav.has_los(actor.pos, ahead)
            and actor.rng.random() < 0.28
        ):
            aim = ahead
        return Intent(
            target_pos=aim,
            priority=Priority.SKILL_HIGH,
            action_type=ActionType.SKILL,
            metadata={"mode": "throw", "skill_name": "throw", "target_id": target.a_id},
        )
    if rivals and actor.cooldown:
        # During reload, prefer a step behind a solid screen over backing up in the open.
        occupied = {p.pos for p in view.actors}
        scores = {
            p: 4 * sum(not nav.has_los(p, a.pos) for a in rivals)
            + min(nav.distance(p, a.pos) for a in rivals)
            - 3 * (p in occupied)
            for p in nav.neighbors[actor.pos]
        }
        return actor.steer(view, scores, "duck", Priority.SKILL_HIGH)
    sightings = [
        v
        for v in view.memory["actors"].values()
        if v["team"] != actor.team and v["pos"] != actor.pos
    ]
    if sightings:
        last = min(sightings, key=lambda v: nav.distance(actor.pos, v["pos"]) - v["last_turn"])
        return actor.route(view, last["pos"], "snow_flank")
    return actor.explore(view, "snow_patrol")
