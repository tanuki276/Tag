"""Seeded, connected game boards. Only escape mode spawns the original key items."""

from random import Random

import numpy as np

from pkg.engine.modes import MODES, TEAM_MODES, TEAMS
from pkg.engine.pathfinder import DIRECTIONS, Pathfinder, add
from pkg.engine.state import WorldState
from pkg.entities.humans.human_base import Human
from pkg.entities.humans.oracle import Oracle
from pkg.entities.onis.oni_base import Oni
from pkg.schema.models import Element


class WorldGenerator:
    def __init__(self, seed=None, generation_cfg=None):
        self.seed = seed
        self.generation_cfg = generation_cfg or {}

    def build_initial_state(self, config):
        world = config["world"]
        size = int(world["grid_size"])
        mode = world.get("mode", "escape")
        if mode not in MODES:
            raise ValueError(f"Unknown game mode: {mode}")
        if size < 9 or size % 2 == 0:
            raise ValueError("grid_size must be odd and at least 9")
        seed = self.seed if self.seed is not None else world.get("seed")
        self.rng = Random(seed)
        grid = (
            self._maze(size) if mode == "maze" else self._arena(size, world["wall_density"], mode)
        )
        nav = Pathfinder(grid)
        cells = list(nav.cells)
        self.rng.shuffle(cells)
        runners = int(config["entities"]["human"]["count"])
        hunters = int(config["entities"]["oni"]["count"]) if MODES[mode].hunters else 0
        if runners < 1 or hunters < 0 or runners + hunters >= len(cells):
            raise ValueError("Invalid player count for this board")
        if mode in TEAM_MODES and runners % 2:
            raise ValueError("Team modes require equal rosters")
        bases = {TEAMS[0]: (size // 2, 2), TEAMS[1]: (size // 2, size - 3)}
        exit_pos = cells.pop()
        if mode in TEAM_MODES:
            cells.append(exit_pos)
            left = sorted(
                (p for p in cells if p[1] < size // 2 and p != bases[TEAMS[0]]),
                key=nav.distances(bases[TEAMS[0]]).get,
            )
            if len(left) < runners // 2:
                raise ValueError("Not enough mirrored starting positions")
            starts = [q for y, x in left[: runners // 2] for q in ((y, x), (y, size - 1 - x))]
        elif mode == "red_light":
            if hunters != 1 or runners > size - 2:
                raise ValueError("Red light needs one watcher and a free starting row")
            starts = [
                (size - 2, 1 + ((size - 2) * (2 * i + 1)) // (2 * runners)) for i in range(runners)
            ]
            self.rng.shuffle(starts)
        elif mode == "maze":
            # Choose separated starts with a comparable route length, then shuffle lane order.
            exit_pos = max(nav.cells, key=nav.distances(exit_pos).get)
            distance = nav.distances(exit_pos)
            band = max(distance.values()) * 0.78
            cells = [p for p in nav.cells if p != exit_pos]
            self.rng.shuffle(cells)
            candidates = sorted(cells, key=lambda p: abs(distance[p] - band))
            starts = self._spread(candidates[: max(16, runners * 3)], runners, nav)
            self.rng.shuffle(starts)
        elif mode == "treasure":
            # Leave collecting space on every side and randomize the first anchor.
            inner = [p for p in cells if min(*p, size - 1 - p[0], size - 1 - p[1]) >= 2]
            starts = self._spread(inner if len(inner) >= runners else cells, runners, nav)
            self.rng.shuffle(starts)
        else:
            starts = self._spread(cells, runners, nav)
            if mode == "last_tile":
                self.rng.shuffle(starts)
        available = [p for p in cells if p not in starts]
        min_dist = self.generation_cfg.get("spawn_logic", {}).get("min_dist_human_to_oni", 6)
        if mode == "red_light":
            seeker_cells = [(1, size // 2)]
        elif hunters:
            distances = [nav.distances(p) for p in starts]
            far = sorted(available, key=lambda p: min(d[p] for d in distances), reverse=True)
            candidates = [p for p in far if min(d[p] for d in distances) >= min_dist]
            if len(candidates) < hunters:
                candidates = far[:hunters]
            self.rng.shuffle(candidates)
            seeker_cells = self._spread(candidates, hunters, nav)
            available = [p for p in available if p not in seeker_cells]
        else:
            seeker_cells = []

        actors = {}
        oracle_count = config["entities"]["human"].get("oracle_count", 0) if mode == "escape" else 0
        for idx, pos in enumerate(starts):
            oracle = idx >= runners - oracle_count
            name = f"ORACLE{idx - (runners - oracle_count):02d}" if oracle else f"H{idx:02d}"
            actor = (Oracle if oracle else Human)(name, pos, config)
            if mode in TEAM_MODES:
                actor.team = TEAMS[idx % 2]
                actor.role = (
                    "GUARD" if mode == "capture_the_flag" and idx < 2 and runners >= 4 else "SCOUT"
                )
                actor.lane_side = 1 if (idx // 2) % 2 else -1
            actors[name] = actor

        roles = ("CHASER", "BLOCKER", "AMBUSHER")
        for idx, pos in enumerate(seeker_cells):
            name = f"O{idx:02d}"
            actors[name] = Oni(name, pos, config, role=roles[idx % len(roles)])
        for actor in actors.values():
            actor.rng = Random(f"{seed}/{actor.a_id}")

        items = {}
        if mode in ("escape", "maze"):
            items[exit_pos] = Element(pos=exit_pos, kind="EXIT")
        if mode == "escape":
            self._escape_items(items, available, config)
        if mode == "treasure":
            count = config["items"]["stars_spawned"]
            if not 0 < count <= len(available):
                raise ValueError("Invalid star count for this board")
            for p in available[:count]:
                items[p] = Element(pos=p, kind="STAR")
        return WorldState(grid, actors, items, config, exit_pos, nav=nav, bases=bases)

    def _spread(self, available, count, nav):
        """Farthest-point placement avoids overlapping or adjacent starting groups."""
        if count > len(available):
            raise ValueError("Not enough free starting positions")
        selected = [available[0]]
        while len(selected) < count:
            fields = [nav.distances(p) for p in selected]
            selected.append(max(available, key=lambda p: min(d[p] for d in fields)))
        return selected

    def _arena(self, size, density, mode):
        mirror = mode in TEAM_MODES
        if not 0 <= density < 0.6:
            raise ValueError("wall_density must be in [0, 0.6)")
        grid = np.zeros((size, size), dtype=np.int8)
        grid[0, :] = grid[-1, :] = grid[:, 0] = grid[:, -1] = 1
        mid = size // 2
        reserved = set()
        if mode == "red_light":
            reserved.update((row, x) for row in (1, 2, size - 2) for x in range(size))
            density *= 0.75
        if mode == "last_tile":
            density *= 0.53
        if mirror:
            reserved.update((r, mid) for r in range(size))
            for x in (2, size - 3):
                reserved.update((mid + dy, x + dx) for dy, dx in (*DIRECTIONS, (0, 0)))
            if mode == "capture_the_flag":
                # Keep the two bases connected by two independent flanking routes.
                # The centre may still be a shortcut or a choke point.
                for x in (2, size - 3):
                    reserved.update((y, x) for y in range(mid - 3, mid + 4))
                for y in (mid - 3, mid + 3):
                    reserved.update((y, x) for x in range(2, size - 2))
                density *= 0.8
        budget = round((size - 2) ** 2 * density)
        # Grow short screens and L shapes, keeping a central lane and spawn areas clear.
        for _ in range(size * size):
            if budget <= 0:
                break
            y = self.rng.randrange(2, size - 2)
            x = self.rng.randrange(2, mid if mirror else size - 2)
            dy, dx = self.rng.choice(DIRECTIONS)
            shape = {(y, x), (y + dy, x + dx)}
            if self.rng.random() < 0.6:
                shape.add((y + dx, x - dy))
            if mirror:
                shape |= {(r, size - 1 - c) for r, c in shape}
            if any(grid[p] or p in reserved for p in shape):
                continue
            for p in shape:
                grid[p] = 1
            nav = Pathfinder(grid)
            if len(nav.distances(nav.cells[0])) != len(nav.cells):
                for p in shape:
                    grid[p] = 0
                continue
            budget -= len(shape)
        return grid

    def _maze(self, size):
        """Randomized depth-first carving with a handful of extra loops for overtaking."""
        grid = np.ones((size, size), dtype=np.int8)
        grid[1, 1] = 0
        stack = [(1, 1)]
        while stack:
            pos = stack[-1]
            choices = []
            for direction in DIRECTIONS:
                between = add(pos, direction)
                nxt = add(between, direction)
                if 0 < nxt[0] < size - 1 and 0 < nxt[1] < size - 1 and grid[nxt]:
                    choices.append((between, nxt))
            if choices:
                between, nxt = self.rng.choice(choices)
                grid[between] = grid[nxt] = 0
                stack.append(nxt)
            else:
                stack.pop()
        chance = self.generation_cfg.get("map_generation", {}).get("maze_shortcuts", 0.045)
        for y in range(1, size - 1):
            for x in range(1, size - 1):
                if grid[y, x] and (y + x) % 2 and self.rng.random() < chance:
                    grid[y, x] = 0
        return grid

    def _escape_items(self, items, available, config):
        rules = config["game_rules"]
        total = rules["total_keys_spawned"]
        needed = rules["num_keys_needed"]
        if not 0 <= needed <= total <= len(available):
            raise ValueError("Not enough keys or available cells to open the exit")
        real = max(needed, round(total * (1 - rules["fake_key_ratio"])))
        for i in range(total):
            p = available.pop()
            items[p] = Element(pos=p, kind="KEY", properties={"real": i < real})
        for kind, option in (("DOLL", "dolls_spawned"), ("MP_POTION", "mp_potions_spawned")):
            for _ in range(min(len(available), config.get("items", {}).get(option, 0))):
                p = available.pop()
                items[p] = Element(pos=p, kind=kind)
