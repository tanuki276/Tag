"""Only pass public goals, line-of-sight observations and bounded memory to agents."""

from pkg.engine.pathfinder import manhattan
from pkg.engine.playground import signal
from pkg.schema.models import Element, LocalView


class InformationMediator:
    def __init__(self, config, learning=None):
        self.config = config
        self.learning = learning or {}

    def get_local_views(self, state):
        active = [a for a in state.actor_data.values() if a.active]
        views = {}
        reports = {}
        for actor in active:
            blind = actor.is_oni and (
                state.hiding
                or (
                    state.mode == "red_light"
                    and signal(state.config["world"]["seed"], state.turn) != "watch"
                )
            )
            vision = actor.vision_range

            def visible(pos, blind=blind, actor=actor, vision=vision):
                return (
                    not blind
                    and manhattan(actor.pos, pos) <= vision
                    and state.nav.has_los(actor.pos, pos)
                )

            others = []
            for other in active:
                if other == actor or not visible(other.pos):
                    continue
                status = other.get_public_status()
                others.append(status)
                if not other.frozen:
                    actor.memory.observe(status, state.turn)
                    if actor.is_oni and not other.is_oni and not other.shield:
                        reports[other.a_id] = status
            elements = []
            for pos, item in state.grid_items.items() if state.mode != "last_tile" else ():
                if visible(pos):
                    # A decoy and a real key are indistinguishable until identified.
                    elements.append(Element(pos=pos, kind=item.kind))
                    actor.memory.known_elements[pos] = {"kind": item.kind, "last_turn": state.turn}
            section = "hunters" if actor.is_oni else "runners"
            actor.memory.prune(
                state.turn, self.learning.get(section, {}).get("memory_turns", 5), visible
            )
            memory = {
                "current_turn": state.turn,
                "nav": state.nav,
                "grid_map": state.grid,
                "mode": state.mode,
                "hiding": state.hiding,
                "learning": self.learning,
                "exit_open": state.exit_open,
                "exit_pos": state.exit_pos if state.exit_open else None,
                "bases": state.bases,
                "flags": state.flags.copy(),
                "territory": state.territory.copy(),
                "frozen": [a.pos for a in active if a.frozen] if not actor.is_oni else [],
            }
            if state.mode == "last_tile":
                memory["gaps"] = frozenset(state.grid_items)
            elif state.mode == "red_light":
                memory["watcher"] = next(a.pos for a in active if a.is_oni)
                memory["signal"] = signal(state.config["world"]["seed"], state.turn)
            views[actor.a_id] = LocalView(
                pos=actor.pos, actors=others, elements=elements, memory=memory
            )

        for actor in active:
            # Reports are never added to the direct line of sight. A teammate can
            # suggest a flank but cannot perform a tag or discovery through a wall.
            if actor.is_oni and self.learning.get("hunters", {}).get("share_sightings", True):
                for name, status in reports.items():
                    if actor.memory.seen_actors.get(name, {}).get("last_turn") != state.turn:
                        actor.memory.observe(status, state.turn)
            views[actor.a_id].memory["actors"] = actor.memory.seen_actors.copy()
            views[actor.a_id].memory["elements"] = actor.memory.known_elements.copy()
        return views
