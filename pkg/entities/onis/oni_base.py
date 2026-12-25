from pkg.engine.pathfinder import add, delta, manhattan
from pkg.entities.actor import BaseActor
from pkg.schema.models import Priority


class Oni(BaseActor):
    def __init__(self, a_id, pos, config, role="CHASER"):
        super().__init__(a_id, pos, config)
        self.is_oni = True
        self.role = role
        self.vision_range = config["entities"]["oni"]["vision_range"]
        self.searched = set()

    def decide(self, view):
        mem = view.memory
        if mem["mode"] == "red_light":
            return self.wait("watch" if mem["signal"] == "watch" else "count")
        if mem["hiding"]:
            return self.wait("count")
        if self.stun or (self.slow_duration and mem["current_turn"] % 2 == 0):
            return self.wait("slow")
        nav = mem["nav"]
        self.visits[self.pos] = self.visits.get(self.pos, 0) + 1
        targets = {
            name: info
            for name, info in mem["actors"].items()
            if not info["is_oni"] and info["pos"] != self.pos
        }
        self.brain.observe(self.pos, 100, 1)
        if not targets:
            if mem["mode"] == "hide_and_seek":
                return self._search(view)
            return self.explore(view, "patrol")

        self.target_node = None
        name = min(
            targets,
            key=lambda key: (
                nav.distance(self.pos, targets[key]["pos"])
                + 2 * (mem["current_turn"] - targets[key]["last_turn"])
            ),
        )
        target = targets[name]
        pos = target["pos"]
        dist = nav.distance(self.pos, pos)
        seen = target["last_turn"] == mem["current_turn"]
        lead = mem["learning"].get("hunters", {}).get("lead_turns", 3)
        destination, mode = pos, "chase" if seen else "investigate"
        if self.role != "CHASER" and dist > 3 and mem["mode"] != "hide_and_seek":
            predicted = self._intercept(nav, pos, target["previous"], lead)
            if predicted != pos:
                destination, mode = predicted, "flank" if self.role == "AMBUSHER" else "intercept"
        return self.route(
            view,
            destination,
            mode,
            Priority.SKILL_HIGH,
            target_id=name,
            dash=seen and 2 <= dist <= 5 and not self.cooldown and mem["mode"] != "hide_and_seek",
        )

    def _intercept(self, nav, pos, prev, lead):
        """Project along open tiles only; try a reachable cut-off just beyond a bend."""
        direction = delta(prev, pos)
        if manhattan(prev, pos) != 1:
            return pos
        cursor = pos
        best, high = pos, float("-inf")
        for travel in range(1, lead + 1):
            nxt = add(cursor, direction)
            if nxt not in nav.neighbors[cursor]:
                # Pick an open corner instead of projecting straight through the screen.
                bends = [p for p in nav.neighbors[cursor] if p != prev]
                if not bends:
                    break
                nxt = min(bends, key=nav.distances(self.pos).get)
                direction = delta(cursor, nxt)
            prev, cursor = cursor, nxt
            arrival = nav.distance(self.pos, cursor)
            if arrival >= nav.distance(self.pos, pos) + travel or cursor == self.pos:
                continue
            choke = len(nav.neighbors[cursor]) == 2
            hidden = not nav.has_los(cursor, pos)
            score = (
                1.5 * choke + (3 if self.role == "AMBUSHER" else 1) * hidden - abs(arrival - travel)
            )
            if score > high:
                high, best = score, cursor
        return best

    def _search(self, view):
        nav = view.memory["nav"]
        reach = self.config["game_rules"]["find_range"]
        self.searched.update(
            p for p in nav.cells if manhattan(self.pos, p) <= reach and nav.has_los(self.pos, p)
        )
        if self.target_node is None or self.target_node in self.searched or self.blocked_turns:
            candidates = [p for p in nav.cells if p not in self.searched]
            if not candidates:
                return self.explore(view, "search")
            friends = [a.pos for a in view.actors if a.is_oni]
            self.target_node = min(
                candidates,
                key=lambda p: (
                    nav.distance(self.pos, p)
                    + 0.12 * nav.exposure(p)
                    + 4 * any(manhattan(f, p) <= 3 for f in friends)
                    + self.rng.random()
                ),
            )
        return self.route(view, self.target_node, "search")
