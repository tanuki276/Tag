from pkg.engine.modes import opponent
from pkg.engine.pathfinder import INF, Pathfinder, manhattan
from pkg.entities.actor import BaseActor
from pkg.entities.humans import playground
from pkg.schema.models import Intent, Priority


class Human(BaseActor):
    """Runner or competitor. Tactical decisions consume only a LocalView."""

    def __init__(self, a_id, pos, config):
        super().__init__(a_id, pos, config)
        settings = config["entities"]["human"]
        self.vision_range = settings["vision_range"]
        self.has_doll = settings.get("initial_dolls", 0) > 0
        self.pending_keys = []
        self.keys_identified = 0
        self.boost = 0
        self.hideout = None
        self.lane_side = 1
        self.lane = None

    def decide(self, view):
        mem = view.memory
        if self.frozen or self.stun:
            return self.wait("frozen" if self.frozen else "stunned")
        if "nav" not in mem:
            mem["nav"] = Pathfinder(mem["grid_map"])
        nav = mem["nav"]
        mode = mem.get("mode", "escape")
        self.visits[self.pos] = self.visits.get(self.pos, 0) + 1
        onis = [a.pos for a in view.actors if a.is_oni]
        threats = list(
            dict.fromkeys(
                onis + [info["pos"] for info in mem.get("actors", {}).values() if info["is_oni"]]
            )
        )
        params = mem.get("learning", {}).get("runners", {})
        radius = params.get("fear_radius", 5)
        nearest = min((nav.distance(self.pos, p) for p in threats), default=INF)
        self.brain.observe(self.pos, nearest, radius)
        can_dash = not self.cooldown and self.stamina >= params.get("dash_cost", 36)

        if mode == "red_light":
            return playground.red_light(self, view)
        if mode == "snowball":
            return playground.snowball(self, view)
        if mode == "last_tile":
            return playground.last_tile(self, view)
        if mode == "hide_and_seek":
            return self._hide(view, threats) if mem["hiding"] else self.wait("hidden")
        if mode == "maze":
            return self._maze(view)
        if mode == "territory":
            return self._paint(view)
        if mode == "capture_the_flag":
            return self._flag(view, can_dash)
        if mode == "treasure":
            return self._collect(view, "STAR")
        goal = mem.get("exit_pos") if mem.get("exit_open") else None
        if goal is not None and nav.distance(self.pos, goal) <= 3:
            return self.route(view, goal, "exit_commit", Priority.URGENT, dash=can_dash)
        if mode == "freeze_tag" and mem["frozen"] and (nearest > 2 or self.shield):
            # Reach an adjacent rescue cell rather than trying to enter the ice.
            frozen = min(mem["frozen"], key=nav.distances(self.pos).get)
            rescue = min(nav.neighbors[frozen], key=nav.distances(self.pos).get)
            if nav.distance(self.pos, rescue) < nearest + 4:
                return self.route(view, rescue, "rescue", Priority.SKILL_HIGH, dash=can_dash)

        if threats and nearest <= radius and not self.shield:
            self.target_node = None
            return self._evade(view, threats, goal, nearest, can_dash, params)
        if goal is not None:
            return self.route(view, goal, "exit", dash=bool(self.boost))
        if mode == "escape":
            return self._collect(view, "KEY")
        return self.explore(view)

    def _evade(self, view, threats, goal, nearest, can_dash, params):
        """Compare routes, not just endpoints: get around a screen without entering a trap."""
        nav = view.memory["nav"]
        friends = {a.pos for a in view.actors if not a.is_oni}
        enemy_fields = [nav.distances(p) for p in threats]
        start_costs = nav.distances(self.pos)
        routes = {}
        for step in nav.neighbors[self.pos]:
            danger = min(d[step] for d in enemy_fields)
            if danger < 2 and nearest > 1:
                continue
            # Look three steps ahead, grouping plans by their first move.
            frontier = [(step, (self.pos, step))]
            for p, path in frontier:
                if len(path) < 4:
                    frontier.extend(
                        (q, path + (q,)) for q in nav.neighbors[p] if start_costs[q] == len(path)
                    )
                separation = min(d[p] for d in enemy_fields)
                covered = all(not nav.has_los(p, q) for q in threats)
                exits = sum(n not in path and n not in friends for n in nav.neighbors[p])
                progress = nav.distance(self.pos, goal) - nav.distance(p, goal) if goal else 0
                score = (
                    1.4 * min(separation, 8)
                    + 1.2 * danger
                    + params.get("cover_bonus", 3.2) * covered
                    + min(exits, 2)
                    - 5 * (exits == 0)
                    - 5 * (step in friends)
                    - 2 * (p in friends)
                    + progress * 0.85
                    - 0.5 * self.brain.trail.count(p)
                )
                if step not in routes or score > routes[step][0]:
                    routes[step] = (score, p, covered, path)
        if not routes:
            return self.wait("cornered")
        step = self.brain.steer(
            self.pos,
            {p: data[0] for p, data in routes.items()},
            self.rng,
            view.memory.get("learning", {}).get("brain", {}),
        )
        _, destination, covered, path = routes[step]
        dash = can_dash and self.brain.alarm >= 0.45 and len(path) >= 3
        return Intent(
            target_pos=path[2] if dash else step,
            priority=Priority.SKILL_HIGH,
            metadata={
                "via": step,
                "goal": destination,
                "dash": dash,
                "mode": "break_sight" if covered else "evade",
            },
        )

    def _hide(self, view, threats):
        nav = view.memory["nav"]
        remaining = self.config["game_rules"]["hide_turns"] - view.memory["current_turn"]
        friends = {a.pos for a in view.actors if not a.is_oni}
        if self.hideout is None or self.hideout in friends or self.blocked_turns:
            candidates = [
                p for p, d in nav.distances(self.pos).items() if d <= remaining and p not in friends
            ]

            def cover(p):
                distance = min((nav.distance(p, t) for t in threats), default=5)
                hidden = all(not nav.has_los(p, t) for t in threats)
                return (
                    8 * hidden
                    + min(8, distance)
                    - 0.65 * nav.exposure(p)
                    - 0.10 * manhattan(self.pos, p)
                    + self.rng.random()
                )

            self.hideout = max(candidates, key=cover)
        return self.route(view, self.hideout, "seek_cover")

    def _maze(self, view):
        """Explore at forks, marking revisits. A visible goal overrides exploration."""
        nav = view.memory["nav"]
        goal = view.memory["exit_pos"]
        if nav.has_los(self.pos, goal):
            return self.route(view, goal, "sprint_finish")
        # Each contestant has a different bias towards the goal versus an untried fork.
        occupied = {a.pos for a in view.actors}
        scores = {
            p: -3 * self.visits.get(p, 0)
            - 0.35 * manhattan(p, goal)
            - 1.8 * (p in occupied)
            - (p == self.prev_pos)
            for p in nav.neighbors[self.pos]
        }
        remaining = self.config["world"]["max_turns"] - view.memory["current_turn"]
        if self.visits[self.pos] >= 3 or remaining <= nav.distance(self.pos, goal) + 10:
            return self.route(view, goal, "maze_route")
        return self.steer(view, scores, "maze_explore", Priority.MOVE_DEFAULT)

    def _collect(self, view, kind):
        nav = view.memory["nav"]
        remembered = [p for p, info in view.memory["elements"].items() if info["kind"] == kind]
        if not remembered:
            return self.explore(view)
        rivals = [nav.distances(a.pos) for a in view.actors if not a.is_oni]
        costs = nav.distances(self.pos)
        # Give up a footrace that a closer competitor is likely to win.
        target = min(remembered, key=lambda p: costs[p] + 4 * any(d[p] < costs[p] for d in rivals))
        self.target_node = None
        return self.route(view, target, kind.lower(), dash=bool(self.boost))

    def _paint(self, view):
        nav = view.memory["nav"]
        tiles = view.memory["territory"]
        teammates = [a.pos for a in view.actors if a.team == self.team]
        distance = nav.distances(self.pos)

        def value(p):
            cluster = sum(tiles.get(q) != self.team for q in nav.neighbors[p])
            crowd = sum(manhattan(q, p) <= 2 for q in teammates)
            return (
                1.3 * (p in tiles)
                + 0.5 * cluster
                - distance[p]
                - 1.5 * crowd
                - self.visits.get(p, 0) * 0.3
                + self.rng.random() * 0.4
            )

        candidates = [p for p in nav.cells if tiles.get(p) != self.team and p != self.pos]
        if not candidates:
            return self.explore(view)
        return self.route(view, max(candidates, key=value), "paint")

    def _flag(self, view, can_dash):
        nav = view.memory["nav"]
        home = view.memory["bases"][self.team]
        away = view.memory["bases"][opponent(self.team)]
        enemies = [a for a in view.actors if a.team != self.team]
        intruders = [a for a in enemies if manhattan(a.pos, home) < manhattan(a.pos, away)]
        if self.role == "GUARD" and not self.carrying:
            if intruders:
                threat = min(
                    intruders, key=lambda a: (not a.carrying, nav.distance(self.pos, a.pos))
                )
                return self.route(view, threat.pos, "guard", Priority.SKILL_HIGH, dash=can_dash)
            # Patrol the entries, leaving the flag itself open.
            gates = [p for p in nav.cells if 3 <= nav.distance(p, home) <= 5 and p != self.pos]
            if self.target_node is None or self.target_node == self.pos or self.blocked_turns:
                self.target_node = self.rng.choice(gates) if gates else home
            return self.route(view, self.target_node, "patrol")
        own_carrier = view.memory["flags"][opponent(self.team)]
        if own_carrier and not self.carrying:
            carrier = next((a for a in view.actors if a.a_id == own_carrier), None)
            if carrier:
                # Trail the carrier rather than occupying its next tile.
                if nav.get_next_step(carrier.pos, home) == self.pos:
                    occupied = {a.pos for a in view.actors}
                    free = [p for p in nav.neighbors[self.pos] if p not in occupied and p != home]
                    # In single file, swap with the carrier so it can lead the convoy.
                    if not free:
                        return Intent(
                            target_pos=carrier.pos,
                            priority=Priority.URGENT,
                            metadata={"mode": "clear_lane"},
                        )
                    return self.route(view, self.rng.choice(free), "clear_lane")
                return self.route(view, carrier.pos, "escort")
        goal = home if self.carrying else away
        # Split the raiders between lanes to draw the defender away from the flag.
        if not self.carrying and manhattan(self.pos, home) < manhattan(self.pos, away):
            mid = nav.width // 2
            if self.lane is None or self.blocked_turns:
                sign = self.lane_side
                choices = [p for p in nav.cells if p[1] == mid and (p[0] - mid) * sign >= 2]
                self.lane = min(
                    choices,
                    key=lambda p: (
                        nav.distance(p, self.pos) + nav.distance(p, away) + 2 * self.rng.random()
                    ),
                    default=away,
                )
            goal = self.lane
        else:
            self.lane = None
        guards = [a for a in enemies if a.role == "GUARD"]
        scores = {}
        for p in nav.neighbors[self.pos]:
            danger = min((nav.distance(a.pos, p) for a in guards), default=10)
            attack = manhattan(p, away) < manhattan(p, home)
            scores[p] = -nav.distance(p, goal) - (
                2.1 if attack and danger < 2 and not self.shield else 0
            )
        return self.steer(
            view,
            scores,
            "return_flag" if self.carrying else "raid",
            Priority.URGENT if self.carrying else Priority.SKILL_MID,
            goal=goal,
            dash=can_dash and (bool(guards) or self.carrying),
        )

    def tick(self):
        super().tick()
        self.boost = max(0, self.boost - 1)
        remaining = []
        for item in self.pending_keys:
            item["remaining"] -= 1
            if item["remaining"] > 0:
                remaining.append(item)
            elif item["real"]:
                self.keys_identified += 1
        self.pending_keys = remaining
