from enum import Enum, auto
from typing import Any

from pkg.schema.models import Element


class ElementType(Enum):
    KEY = auto()
    EXIT = auto()
    TRAP = auto()
    DOLL = auto()


class ElementInteractor:
    @staticmethod
    def interact(element: Element, actor: Any) -> tuple[str, dict[str, Any]]:
        element.properties["discovered"] = True

        if element.kind == ElementType.TRAP.name:
            return "TRAP_TRIGGERED", {"alive": False}

        if element.kind == ElementType.KEY.name:
            return "KEY_PICKED", {"has_key": True}

        if element.kind == ElementType.EXIT.name:
            return "EXIT_REACHED", {"can_escape": True}

        return "NONE", {}
