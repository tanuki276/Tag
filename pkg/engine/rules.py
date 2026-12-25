"""Post-movement rules. Touch is cardinal or an actual crossing, never through a wall."""

from pkg.engine.modes import TEAM_MODES, TEAMS, opponent
from pkg.engine.pathfinder import manhattan
from pkg.entities.onis.oni_base import Oni


def touched(a, b, actions):
    if manhattan(a.pos, b.pos) <= 1:
        return True
    # Synchronize both paths. A dash cannot skip through a player, and merely
    # following someone through the same cell a step later isn't a tag.
    pa = actions[a.a_id].path or [a.pos]
    pb = actions[b.a_id].path or [b.pos]
    for i in range(1, max(len(pa), len(pb))):
        a0, a1 = pa[min(i - 1, len(pa) - 1)], pa[min(i, len(pa) - 1)]
        b0, b1 = pb[min(i - 1, len(pb) - 1)], pb[min(i, len(pb) - 1)]
        if a1 == b1 or (a0 == b1 and b0 == a1):
            return True
    return False


def play_tag(state, actions):
    mode = state.mode
    hunters = [a for a in state.actor_data.values() if a.is_oni and a.active and not a.stun]
    frozen = [h for h in state.runners if h.frozen]
    for runner in state.runners:
        if not runner.active or runner.frozen or runner.shield:
            continue
        for hunter in hunters:
            if mode == "hide_and_seek":
                reach = min(hunter.vision_range, state.config["game_rules"]["find_range"])
                if manhattan(hunter.pos, runner.pos) > reach or not state.nav.has_los(
                    hunter.pos, runner.pos
                ):
                    continue
            elif not touched(runner, hunter, actions):
                continue

            if runner.has_doll and mode == "escape":
                runner.has_doll = False
                runner.shield = state.config["entities"]["human"]["doll_relief_turns"]
                state.emit("shield", runner, hunter)
            elif mode == "infection":
                new = Oni(runner.a_id, runner.pos, state.config, role="AMBUSHER")
                new.rng, new.stun = runner.rng, 2
                state.actor_data[runner.a_id] = new
                state.emit("convert", hunter, runner, runner.pos)
            elif mode == "freeze_tag":
                runner.frozen = True
                state.emit("freeze", hunter, runner, runner.pos)
            else:
                runner.alive = False
                actions[runner.a_id].status_update["alive"] = False
                state.emit(
                    "found" if mode == "hide_and_seek" else "tag", hunter, runner, runner.pos
                )
            break

    # A player frozen this turn cannot immediately thaw. No chained rescue by a
    # newly thawed player until the next turn.
    rescuers = [h for h in state.runners if h.active and not h.frozen]
    for ice in frozen:
        helper = next((a for a in rescuers if manhattan(a.pos, ice.pos) == 1), None)
        if helper:
            ice.frozen = False
            ice.shield = state.config["game_rules"].get("rescue_shield_turns", 4)
            state.emit("rescue", helper, ice, ice.pos)


def pick_up_items(state):
    for actor in state.runners:
        if not actor.active:
            continue
        item = state.grid_items.get(actor.pos)
        if not item or item.kind == "EXIT":
            continue
        if item.kind == "KEY":
            actor.pending_keys.append(
                {
                    "remaining": max(1, state.config["game_rules"]["identify_time"]),
                    "real": item.properties["real"],
                }
            )
        elif item.kind == "DOLL":
            actor.has_doll = True
        elif item.kind == "MP_POTION" and actor.job == "ORACLE":
            actor.mp_charge = min(actor.mp_charge + 350, actor.max_mp_charge)
        else:
            continue
        del state.grid_items[actor.pos]
        state.emit(item.kind.lower(), actor)


def collect_stars(state):
    for actor in state.runners:
        if actor.pos in state.grid_items:
            actor.score += 1
            del state.grid_items[actor.pos]
            state.emit("star", actor)
        state.scores[actor.a_id] = actor.score
    if not state.grid_items:
        finish_by_score(state, "STARS_COLLECTED")


def play_teams(state, actions):
    if state.mode == "territory":
        for actor in state.runners:
            state.territory[actor.pos] = actor.team
        state.scores = {t: list(state.territory.values()).count(t) for t in TEAMS}
        if len(state.territory) == len(state.nav.cells):
            finish_by_score(state, "BOARD_PAINTED")
        return

    # Only a player on their own half can send an invading opponent home.
    # Use the pre-respawn board for all tag tests so a reset cannot trigger a second tag.
    def on_home_side(a):
        return manhattan(a.pos, state.bases[a.team]) < manhattan(
            a.pos, state.bases[opponent(a.team)]
        )

    resets = {}
    for defender in state.runners:
        if defender.role != "GUARD" or defender.stun or not on_home_side(defender):
            continue
        for rival in state.runners:
            if (
                rival.team != defender.team
                and not rival.shield
                and not on_home_side(rival)
                and touched(defender, rival, actions)
            ):
                resets[rival] = defender
                break
    for rival, defender in resets.items():
        state.emit("defend", defender, rival, rival.pos)
        rival.carrying = False
        if state.flags[defender.team] == rival.a_id:
            state.flags[defender.team] = None
        occupied = {a.pos for a in state.runners}
        home = state.bases[rival.team]
        rival.pos = min(
            (p for p in state.nav.cells if p not in occupied), key=state.nav.distances(home).get
        )
        rival.shield = 3
        rival.stun = 1
        defender.stun = 2
        actions[rival.a_id].target_pos = rival.pos

    for actor in state.runners:
        away = opponent(actor.team)
        if actor.carrying and actor.pos == state.bases[actor.team]:
            actor.carrying = False
            state.flags[away] = None
            state.scores[actor.team] += 1
            state.emit("score", actor)
        elif actor.pos == state.bases[away] and not state.flags[away]:
            actor.carrying = True
            actor.shield = 5
            state.flags[away] = actor.a_id
            state.emit("flag", actor)
    if max(state.scores.values()) >= state.config["game_rules"]["flag_target"]:
        finish_by_score(state, "FLAGS_HOME")


def finish_by_score(state, reason):
    high = max(state.scores.values())
    leaders = [name for name, score in state.scores.items() if score == high]
    state.finish(leaders[0] if len(leaders) == 1 else "draw", reason)


def time_up(state):
    if state.mode in TEAM_MODES or state.mode in {"treasure", "last_tile"}:
        finish_by_score(state, "TIME_UP")
    elif state.mode == "red_light":
        state.finish("hunters", "WATCHER_WINS")
    elif state.mode == "maze":
        state.finish("draw", "MAZE_TIMEOUT")
    elif state.mode == "escape" and state.config["game_rules"].get("escape_enabled", True):
        state.finish(state.escape_winner(), "TIME_UP")
    else:
        state.finish("runners", "SURVIVED")
