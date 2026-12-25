from random import Random

from pkg.entities.agents import FlyBrain
from pkg.entities.traits.memory import EntityMemory
from pkg.schema.models import ActionType, ActorStatus, Intent, Priority


class BaseActor:
    def __init__(self, a_id, pos, config):
        self.a_id = str(a_id)
        self.pos = self.prev_pos = tuple(map(int, pos))
        self.config = config
        self.alive = True
        self.escaped = self.is_oni = self.frozen = self.carrying = False
        self.team = self.job = self.role = None
        self.score = self.shield = self.stun = self.slow_duration = self.cooldown = 0
        self.stamina = 100
        self.memory = EntityMemory()
        self.brain = FlyBrain()
        self.rng = Random(f"{config['world'].get('seed')}/{self.a_id}")
        self.visits = {}
        self.target_node = None
        self.blocked_turns = 0

    @property
    def active(self):
        return self.alive and not self.escaped

    def get_public_status(self):
        return ActorStatus(**{key: getattr(self, key) for key in ActorStatus.model_fields})

    def get_status(self):
        return self.get_public_status().model_dump()

    def commit_status(self, target_pos, status_update):
        if target_pos is not None:
            self.prev_pos, self.pos = self.pos, tuple(target_pos)
        for attr, value in status_update.items():
            if not attr.startswith("_") and hasattr(self, attr):
                setattr(self, attr, value)

    def tick(self):
        for attr in ("stun", "shield", "slow_duration", "cooldown"):
            setattr(self, attr, max(0, getattr(self, attr) - 1))

    def wait(self, mode):
        return Intent(
            target_pos=self.pos,
            priority=Priority.WAIT,
            action_type=ActionType.STAY,
            metadata={"mode": mode},
        )

    def steer(self, view, scores, mode, priority, *, goal=None, dash=False, **metadata):
        """Pick a legal first step and explicitly record a dash bend for animation."""
        nav = view.memory["nav"]
        params = view.memory.get("learning", {}).get("brain", {})
        chosen = self.brain.steer(self.pos, scores, self.rng, params)
        if chosen == self.pos:
            return self.wait(mode)
        target = chosen
        if dash and goal in nav.neighbors and chosen != goal:
            nxt = nav.get_next_step(chosen, goal)
            if nxt != self.pos:
                target = nxt
        return Intent(
            target_pos=target,
            priority=priority,
            metadata={
                "mode": mode,
                "dash": target != chosen,
                "via": chosen,
                "goal": goal,
                **metadata,
            },
        )

    def route(self, view, goal, mode, priority=Priority.MOVE_DEFAULT, **metadata):
        nav = view.memory["nav"]
        if goal == self.pos:
            return self.wait(mode)
        allies = {a.pos for a in view.actors if a.is_oni == self.is_oni and a.team == self.team}
        scores = {
            p: -2 * nav.distance(p, goal) - (3.8 if p in allies else 0)
            for p in nav.neighbors[self.pos]
        }
        return self.steer(view, scores, mode, priority, goal=goal, **metadata)

    def explore(self, view, mode="explore"):
        """Stick with a frontier. Prefer unvisited pockets and spread out with allies."""
        nav = view.memory["nav"]
        if self.target_node is None or self.target_node == self.pos or self.blocked_turns > 1:
            candidates = self.rng.sample(nav.cells, min(len(nav.cells), 24))
            friends = [a.pos for a in view.actors if a.is_oni == self.is_oni]
            self.target_node = max(
                candidates,
                key=lambda p: (
                    min(nav.distance(p, self.pos), 7)
                    - 6 * self.visits.get(p, 0)
                    + min((min(nav.distance(p, q), 5) for q in friends), default=0)
                ),
            )
        return self.route(view, self.target_node, mode)
