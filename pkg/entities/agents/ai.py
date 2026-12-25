"""A small fly-inspired steering circuit for the game, not a connectome model."""

from collections import deque
from math import tanh

from pkg.engine.pathfinder import DIRECTIONS, delta


class FlyBrain:
    """Four competing heading channels plus a transient looming response.

    Navigation supplies the affordance of each *legal first step*. A decaying
    heading trace smooths turns. Repeated visits adapt out, while approaching
    threats raise arousal so an escape can override a habitual heading.
    """

    def __init__(self):
        self.heading = {direction: 0.0 for direction in DIRECTIONS}
        self.trail = deque(maxlen=9)
        self.alarm = 0.0
        self.last_size = 0.0

    def observe(self, pos, nearest, radius):
        self.trail.append(pos)
        size = max(0.0, 1.0 - (nearest - 1) / max(1, radius))
        looming = max(0.0, size - self.last_size)
        self.last_size = size
        self.alarm = min(1.0, 0.55 * self.alarm + 0.50 * size + 0.85 * looming)

    def steer(self, pos, scores, rng, params):
        if not scores:
            return pos
        persistence = params.get("heading_persistence", 0.35)
        inhibition = params.get("lateral_inhibition", 0.24)
        habituation = params.get("habituation", 0.5)
        noise = params.get("noise", 0.18)
        best = max(scores.values())
        activation = {}
        for step, value in scores.items():
            direction = delta(pos, step)
            trace = self.heading.get(direction, 0.0)
            novelty = habituation * min(3, self.trail.count(step))
            drive = value - best + (1.0 - self.alarm) * (persistence * trace - novelty)
            activation[step] = tanh(drive / 2) + rng.uniform(-noise, noise)
        # Leaky lateral inhibition. Suppress the opposite direction most strongly.
        for _ in range(3):
            old = activation.copy()
            for step, level in old.items():
                opposite = (2 * pos[0] - step[0], 2 * pos[1] - step[1])
                activation[step] = tanh(level - inhibition * max(0, old.get(opposite, -1) + 0.5))
        chosen = max(activation, key=activation.get)
        for direction in self.heading:
            self.heading[direction] = 0.45 * self.heading[direction] + 0.55 * (
                delta(pos, chosen) == direction
            )
        return chosen
