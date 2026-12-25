from pkg.entities.humans.human_base import Human
from pkg.schema.models import ActionType, Intent, Priority


class Oracle(Human):
    """Escape support character. Skills require direct sight and cost MP once."""

    def __init__(self, a_id, pos, config):
        super().__init__(a_id, pos, config)
        self.job = "ORACLE"
        params = config["entities"]["oracle"]
        self.vision_range = params["vision_range"]
        self.mp_charge = params["initial_mp"]
        self.max_mp_charge = params["max_mp"]
        self.mp_recover = params["mp_recover"]

    def decide(self, view):
        enemies = [a for a in view.actors if a.is_oni]
        allies = [a for a in view.actors if not a.is_oni]
        if enemies and self.mp_charge >= 350 and not self.stun and not self.frozen:
            nearest = min(enemies, key=lambda a: view.memory["nav"].distance(self.pos, a.pos))
            if view.memory["nav"].distance(self.pos, nearest.pos) <= 5:
                support = self.mp_charge >= 700 and len(allies) >= 2
                return Intent(
                    target_pos=self.pos,
                    priority=Priority.SKILL_HIGH,
                    action_type=ActionType.SKILL,
                    metadata={
                        "skill_name": "asclepius" if support else "negative_chain_reaction",
                        "target_id": nearest.a_id,
                        "mode": "boost" if support else "slow",
                    },
                )
        return super().decide(view)

    def tick(self):
        super().tick()
        self.mp_charge = min(self.max_mp_charge, self.mp_charge + self.mp_recover)
