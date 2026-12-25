from typing import Any

import numpy as np

from pkg.schema.models import IActor


class EffectCalculator:
    @staticmethod
    def calculate_fear_debuff(
        human_pos: tuple[int, int], onis: list[IActor], config: dict[str, Any]
    ) -> float:
        settings = config.get("runners", config.get("human_adaptation", {}))
        fear_radius = settings.get("fear_radius", 5)
        h_p = np.array(human_pos)

        nearby_count = 0
        for o in onis:
            if o.pos is None:
                continue
            if np.linalg.norm(h_p - np.array(o.pos), ord=1) <= fear_radius:
                nearby_count += 1

        if nearby_count == 0:
            return 1.0
        return max(0.5, 1.0 - (nearby_count * 0.2))

    @staticmethod
    def is_intercepted(
        h_prev: tuple[int, int],
        h_next: tuple[int, int],
        o_prev: tuple[int, int],
        o_next: tuple[int, int],
    ) -> bool:
        return h_prev == o_next and h_next == o_prev
