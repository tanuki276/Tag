"""Public protocols shared by the engine and tools that inspect a match."""

from typing import Protocol, runtime_checkable

import numpy as np

from pkg.schema.models import Action, Element, IActor, IGrid, Intent, StepResult

__all__ = ["IActor", "IGrid", "IResolver", "IState"]


@runtime_checkable
class IState(Protocol):
    grid: np.ndarray
    actor_data: dict[str, IActor]
    grid_items: dict[tuple[int, int], Element]
    turn: int
    is_terminal: bool
    termination_reason: str
    exit_open: bool
    exit_pos: tuple[int, int]

    def apply(self, resolved_actions: dict[str, Action]) -> "IState": ...
    def export_step_result(
        self, intents: dict[str, Intent], resolved_actions: dict[str, Action]
    ) -> StepResult: ...


@runtime_checkable
class IResolver(Protocol):
    def resolve(self, intents: dict[str, Intent], state: IState) -> dict[str, Action]: ...
