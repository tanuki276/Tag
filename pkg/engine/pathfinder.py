"""Shared, lazy distance fields for a static board. Coordinates are (row, column)."""

from collections import deque

import numpy as np

DIRECTIONS = ((0, 1), (1, 0), (0, -1), (-1, 0))
INF = 1_000_000


def add(a, b):
    return a[0] + b[0], a[1] + b[1]


def delta(start, end):
    return end[0] - start[0], end[1] - start[1]


def manhattan(a, b):
    return abs(a[0] - b[0]) + abs(a[1] - b[1])


class Pathfinder:
    """Cardinal moves keep a mascot's full footprint clear of wall corners."""

    def __init__(self, grid):
        self.grid = grid
        self.height, self.width = grid.shape
        self.cells = [tuple(map(int, p)) for p in np.argwhere(grid == 0)]
        valid = set(self.cells)
        self.neighbors = {
            p: tuple(n for d in DIRECTIONS if (n := add(p, d)) in valid) for p in self.cells
        }
        self._distances = {}
        self._sight = {}
        self._exposure = {}

    def get_neighbors(self, pos):
        return self.neighbors.get(tuple(pos), ())

    def distances(self, goal):
        """BFS from the goal. Reuse it between actors, for routing and threat scoring."""
        if goal not in self.neighbors:
            return {}
        if goal not in self._distances:
            costs = {goal: 0}
            queue = deque([goal])
            while queue:
                pos = queue.popleft()
                for n in self.neighbors[pos]:
                    if n not in costs:
                        costs[n] = costs[pos] + 1
                        queue.append(n)
            self._distances[goal] = costs
        return self._distances[goal]

    def distance(self, start, goal):
        return self.distances(goal).get(start, INF)

    def get_path(self, start, goal):
        start, goal = tuple(start), tuple(goal)
        costs = self.distances(goal)
        path = [start]
        if start in costs:
            while path[-1] != goal:
                path.append(min(self.neighbors[path[-1]], key=costs.get))
        return path

    def get_next_step(self, start, goal):
        path = self.get_path(start, goal)
        return path[min(1, len(path) - 1)]

    def generate_dijkstra_map(self, goal):
        result = np.full(self.grid.shape, np.inf)
        for pos, distance in self.distances(tuple(goal)).items():
            result[pos] = distance
        return result

    def has_los(self, start, end):
        key = (start, end) if start <= end else (end, start)
        if key not in self._sight:
            self._sight[key] = self._trace(*key)
        return self._sight[key]

    def _trace(self, start, end):
        """Symmetric supercover ray. A wall at either corner blocks a diagonal peek."""
        if start not in self.neighbors or end not in self.neighbors:
            return False
        y, x = start
        dy, dx = delta(start, end)
        sy, sx = (1 if dy > 0 else -1), (1 if dx > 0 else -1)
        ny, nx = abs(dy), abs(dx)
        iy = ix = 0
        while ix < nx or iy < ny:
            error = (1 + 2 * ix) * ny - (1 + 2 * iy) * nx
            if error == 0 and (
                (y + sy, x) not in self.neighbors or (y, x + sx) not in self.neighbors
            ):
                return False
            if error <= 0:
                ix += 1
                x += sx
            if error >= 0:
                iy += 1
                y += sy
            if (y, x) not in self.neighbors:
                return False
        return True

    def exposure(self, pos):
        """How many nearby cells have a direct view of this spot?"""
        if pos not in self._exposure:
            self._exposure[pos] = sum(
                self.has_los(pos, other) for other in self.cells if manhattan(pos, other) <= 4
            )
        return self._exposure[pos]
