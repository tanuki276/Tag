"""Observations belong to one actor in one match, and expire even without new sightings."""


class EntityMemory:
    def __init__(self):
        self.known_elements = {}
        self.seen_actors = {}

    def observe(self, other, turn):
        last = self.seen_actors.get(other.a_id)
        # Do not infer a velocity through a wall or across a gap in sightings.
        previous = last["pos"] if last and last["last_turn"] == turn - 1 else other.pos
        self.seen_actors[other.a_id] = {
            "pos": other.pos,
            "previous": previous,
            "is_oni": other.is_oni,
            "last_turn": turn,
            "team": other.team,
            "carrying": other.carrying,
        }

    def prune(self, turn, retention, visible_empty):
        self.seen_actors = {
            name: info
            for name, info in self.seen_actors.items()
            if turn - info["last_turn"] <= retention
            and (info["last_turn"] == turn or not visible_empty(info["pos"]))
        }
        self.known_elements = {
            pos: info
            for pos, info in self.known_elements.items()
            if turn - info["last_turn"] <= 20
            and (info["last_turn"] == turn or not visible_empty(pos))
        }
