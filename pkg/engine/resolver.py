"""Resolve simultaneous movement one tile at a time, preserving each actual path."""

from pkg.engine.pathfinder import manhattan
from pkg.engine.playground import prepare_throw
from pkg.schema.models import Action, ActionType


class ActionResolver:
    def __init__(self, config, learning=None):
        self.config = config
        self.learning = learning or {}

    def resolve(self, intents, state):
        actors = {key: state.actor_data[key] for key in intents}
        positions = {key: a.pos for key, a in actors.items()}
        actions = {name: Action(target_pos=p, path=[p]) for name, p in positions.items()}
        dash_cost = self.learning.get("runners", {}).get("dash_cost", 36)
        paths = {}
        for name, actor in actors.items():
            intent = intents[name]
            if intent.action_type == ActionType.SKILL:
                if state.mode == "snowball":
                    prepare_throw(actor, intent, actions[name], state)
                else:
                    self._skill(actor, intent, actions, state)
            if actor.stun or actor.frozen or intent.action_type != ActionType.MOVE:
                paths[name] = []
                continue
            if state.mode == "last_tile":
                cell = intent.target_pos
                safe = (
                    cell in state.nav.neighbors[actor.pos]
                    and cell not in state.grid_items
                    and cell not in positions.values()
                )
                paths[name] = [cell] if safe else []
                continue
            via = intent.metadata.get("via")
            goal = intent.target_pos
            if via in state.nav.neighbors[actor.pos] and goal in state.nav.neighbors[via]:
                steps = [via, goal]
            else:
                steps = state.nav.get_path(actor.pos, goal)[1:3]
            dash = (
                intent.metadata.get("dash")
                and not actor.cooldown
                and (actor.is_oni or actor.stamina >= dash_cost)
            )
            paths[name] = steps[: 2 if dash else 1]

        # Rotate equal-priority ties. A column of players can advance into vacated
        # cells together. A blocked chain must stop all the way back to its tail.
        names = list(intents)
        shift = state.turn % len(names) if names else 0
        order = sorted(names[shift:] + names[:shift], key=lambda k: -intents[k].priority)
        for tick in range(2):
            moves = {}
            claimed = set()
            for name in order:
                if tick >= len(paths[name]) or len(actions[name].path) != tick + 1:
                    continue
                cell = paths[name][tick]
                if cell not in claimed:
                    moves[name] = cell
                    claimed.add(cell)
            occupied = {p: name for name, p in positions.items()}
            while True:
                blocked = [
                    name for name, p in moves.items() if p in occupied and occupied[p] not in moves
                ]
                if not blocked:
                    break
                for name in blocked:
                    del moves[name]
            if tick == 0 and state.mode != "last_tile":
                # A failed request for the same occupied cell should not pin a queue.
                for name in order:
                    if name in moves or not paths[name] or actors[name].blocked_turns < 2:
                        continue
                    free = [
                        p
                        for p in state.nav.neighbors[positions[name]]
                        if p not in occupied and p not in claimed
                    ]
                    if free:
                        cell = min(free, key=state.nav.distances(paths[name][-1]).get)
                        moves[name] = cell
                        claimed.add(cell)
                        paths[name] = [cell]
            for name, p in moves.items():
                positions[name] = p
                actions[name].path.append(p)
                actions[name].target_pos = p

        for name, actor in actors.items():
            action = actions[name]
            updates = action.status_update
            distance = len(action.path) - 1
            updates["blocked_turns"] = (
                actor.blocked_turns + 1 if not distance and paths[name] else 0
            )
            if actor.is_oni and distance == 2:
                updates["cooldown"] = self.learning.get("hunters", {}).get("dash_cooldown", 6)
            elif not actor.is_oni:
                if distance == 2:
                    updates["cooldown"] = 2
                    cost = dash_cost // 2 if actor.boost else dash_cost
                    updates["stamina"] = max(0, actor.stamina - cost)
                else:
                    recover = self.learning.get("runners", {}).get("recovery", 4)
                    updates["stamina"] = min(
                        100, actor.stamina + recover * (2 if not distance else 1)
                    )
        return actions

    @staticmethod
    def _skill(actor, intent, actions, state):
        if actor.job != "ORACLE" or actor.mp_charge < 350 or actor.stun or actor.frozen:
            return
        skill = intent.metadata.get("skill_name")
        target = state.actor_data.get(intent.metadata.get("target_id"))
        if skill == "asclepius":
            for key, action in actions.items():
                ally = state.actor_data[key]
                if (
                    not ally.is_oni
                    and manhattan(actor.pos, ally.pos) <= actor.vision_range
                    and state.nav.has_los(actor.pos, ally.pos)
                ):
                    action.status_update["boost"] = 6
        elif (
            skill == "negative_chain_reaction"
            and target
            and target.active
            and target.is_oni
            and manhattan(actor.pos, target.pos) <= actor.vision_range
            and state.nav.has_los(actor.pos, target.pos)
        ):
            for key, action in actions.items():
                other = state.actor_data[key]
                if (
                    other.is_oni
                    and manhattan(target.pos, other.pos) <= 3
                    and state.nav.has_los(target.pos, other.pos)
                ):
                    action.status_update["slow_duration"] = 5 if target is other else 2
        else:
            return
        actions[actor.a_id].status_update.update(mp_charge=actor.mp_charge - 350, _skill=skill)
