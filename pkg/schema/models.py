from enum import Enum, IntEnum
from typing import Any, Protocol, runtime_checkable

from pydantic import BaseModel, Field


class ActionType(str, Enum):
    MOVE = "MOVE"
    STAY = "STAY"
    SKILL = "SKILL"


class Priority(IntEnum):
    LOW = 0
    WAIT = 10
    MOVE_DEFAULT = 20
    SKILL_MID = 50
    SKILL_HIGH = 80
    URGENT = 100


class Element(BaseModel):
    pos: tuple[int, int]
    kind: str
    properties: dict[str, Any] = Field(default_factory=dict)


class ActorStatus(BaseModel):
    a_id: str
    pos: tuple[int, int]
    is_oni: bool
    alive: bool = True
    escaped: bool = False
    role: str | None = None
    job: str | None = None
    stamina: int | None = None
    team: str | None = None
    frozen: bool = False
    carrying: bool = False
    shield: int = 0
    score: int = 0


class LocalView(BaseModel):
    pos: tuple[int, int]
    actors: list[ActorStatus] = Field(default_factory=list)
    elements: list[Element] = Field(default_factory=list)
    memory: dict[str, Any] = Field(default_factory=dict)


class Intent(BaseModel):
    target_pos: tuple[int, int]
    priority: int = int(Priority.MOVE_DEFAULT)
    action_type: ActionType = ActionType.MOVE
    metadata: dict[str, Any] = Field(default_factory=dict)


class Action(BaseModel):
    target_pos: tuple[int, int] | None
    status_update: dict[str, Any] = Field(default_factory=dict)
    path: list[tuple[int, int]] = Field(default_factory=list)


class Event(BaseModel):
    kind: str
    actor: str
    pos: tuple[int, int]
    target: str | None = None


class StepResult(BaseModel):
    turn: int
    intents: dict[str, Intent]
    actions: dict[str, Action]
    snapshot: dict[str, dict[str, Any]]
    is_terminal: bool
    termination_reason: str = ""
    winner: str = ""
    events: list[Event] = Field(default_factory=list)
    scores: dict[str, int] = Field(default_factory=dict)


@runtime_checkable
class IGrid(Protocol):
    shape: tuple[int, int]

    def is_walkable(self, pos: tuple[int, int]) -> bool: ...
    def in_bounds(self, pos: tuple[int, int]) -> bool: ...


@runtime_checkable
class IActor(Protocol):
    a_id: str
    pos: tuple[int, int]
    is_oni: bool
    alive: bool
    escaped: bool

    def decide(self, view: LocalView) -> Intent: ...
    def get_public_status(self) -> ActorStatus: ...
    def commit_status(
        self, target_pos: tuple[int, int] | None, status_update: dict[str, Any]
    ) -> None: ...
    def tick(self) -> None: ...
