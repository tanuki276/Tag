"""Mutable state for one match. Snapshots and events are value objects."""

from pkg.engine import playground, rules
from pkg.engine.modes import TEAM_MODES, TEAMS
from pkg.engine.pathfinder import Pathfinder
from pkg.schema.models import Event, StepResult


class WorldState:
    def __init__(self, grid, actor_data, map_elements, config, exit_pos, *, nav=None, bases=None):
        self.grid = grid
        self.nav = nav or Pathfinder(grid)
        self.actor_data = actor_data
        self.starts = {key: a.pos for key, a in actor_data.items()}
        self.grid_items = dict(map_elements)
        self.config = config
        self.mode = config["world"].get("mode", "escape")
        self.max_turns = config["world"]["max_turns"]
        self.turn = 0
        self.is_terminal = False
        self.termination_reason = ""
        self.winner = ""
        self.exit_open = self.mode == "maze"
        self.exit_pos = tuple(map(int, exit_pos))
        self.events = []
        self.bases = bases or {}
        self.flags = dict.fromkeys(TEAMS)
        self.scores = dict.fromkeys(TEAMS, 0) if self.mode in TEAM_MODES else {}
        self.territory = {}
        if self.mode == "territory":
            self.territory.update({a.pos: a.team for a in actor_data.values()})
            self.scores = {t: list(self.territory.values()).count(t) for t in TEAMS}

    @property
    def hiding(self):
        return self.mode == "hide_and_seek" and self.turn < self.config["game_rules"]["hide_turns"]

    @property
    def runners(self):
        return [a for a in self.actor_data.values() if not a.is_oni]

    def emit(self, kind, actor, target=None, pos=None):
        self.events.append(
            Event(
                kind=kind,
                actor=actor.a_id,
                pos=pos or actor.pos,
                target=target.a_id if target is not None else None,
            )
        )

    def finish(self, winner, reason):
        self.winner = winner
        self.termination_reason = reason
        self.is_terminal = True

    def apply(self, resolved_actions):
        was_hiding = self.hiding
        self.turn += 1
        self.events = []
        for a_id, actor in self.actor_data.items():
            action = resolved_actions.get(a_id)
            if not actor.active:
                continue
            before = getattr(actor, "keys_identified", 0)
            pending = len(getattr(actor, "pending_keys", []))
            actor.tick()
            if before < getattr(actor, "keys_identified", 0):
                self.emit("identified", actor)
            elif pending > len(getattr(actor, "pending_keys", [])):
                self.emit("decoy", actor)
            if action:
                actor.commit_status(action.target_pos, action.status_update)
                if "_skill" in action.status_update:
                    self.emit(action.status_update["_skill"], actor)

        if self.mode == "snowball":
            playground.snowball(self, resolved_actions)
        elif self.mode == "last_tile":
            playground.last_tile(self, resolved_actions)
        elif self.mode == "red_light":
            playground.red_light(self, resolved_actions)
        elif self.mode in TEAM_MODES:
            rules.play_teams(self, resolved_actions)
        elif self.mode == "maze":
            for actor in self.runners:
                if actor.pos == self.exit_pos:
                    actor.escaped = True
                    self.emit("finish", actor)
                    self.finish(actor.a_id, "MAZE_FINISHED")
                    break
        elif self.mode == "treasure":
            rules.collect_stars(self)
        else:
            if not was_hiding:
                rules.play_tag(self, resolved_actions)
            if self.mode == "escape":
                rules.pick_up_items(self)
                self._check_exit_condition()
            self._check_termination()

        if not self.is_terminal and self.turn >= self.max_turns:
            rules.time_up(self)
        return self

    def _check_exit_condition(self):
        if not self.config["game_rules"].get("escape_enabled", True):
            self.exit_open = False
            return
        required = self.config["game_rules"]["num_keys_needed"]
        if not self.exit_open and sum(h.keys_identified for h in self.runners) >= required:
            self.exit_open = True
            self.emit("unlock", self.runners[0], pos=self.exit_pos)
        for actor in self.runners:
            if self.exit_open and actor.active and actor.pos == self.exit_pos:
                actor.escaped = True
                self.emit("escape", actor)

    def escape_winner(self):
        return (
            "runners" if sum(h.escaped for h in self.runners) * 2 > len(self.runners) else "hunters"
        )

    def _check_termination(self):
        if any(h.active and not h.frozen for h in self.runners):
            return
        escaped = sum(h.escaped for h in self.runners)
        if self.mode == "escape" and escaped:
            self.finish(
                self.escape_winner(),
                "PERFECT_ESCAPE" if escaped == len(self.runners) else "PARTIAL_ESCAPE",
            )
        else:
            reason = {
                "infection": "ALL_CONVERTED",
                "freeze_tag": "ALL_FROZEN",
                "hide_and_seek": "ALL_FOUND",
            }.get(self.mode, "ALL_TAGGED")
            self.finish("hunters", reason)

    def get_snapshot(self):
        snapshot = {}
        for name, actor in self.actor_data.items():
            data = actor.get_status()
            data["alarm"] = round(actor.brain.alarm, 4)
            for attr in (
                "has_doll",
                "keys_identified",
                "mp_charge",
                "boost",
                "slow_duration",
                "blocked_turns",
                "stun",
                "cooldown",
            ):
                if hasattr(actor, attr):
                    data[attr] = getattr(actor, attr)
            snapshot[name] = data
        return snapshot

    def export_step_result(self, intents, resolved_actions):
        return StepResult(
            turn=self.turn,
            intents=intents,
            actions=resolved_actions,
            snapshot=self.get_snapshot(),
            is_terminal=self.is_terminal,
            termination_reason=self.termination_reason,
            winner=self.winner,
            scores=self.scores.copy(),
            events=self.events.copy(),
        )

    def get_summary(self):
        return {
            "turn": self.turn,
            "mode": self.mode,
            "alive_in_field": sum(h.active and not h.frozen for h in self.runners),
            "escaped": sum(h.escaped for h in self.runners),
            "captured": sum(not h.alive for h in self.runners),
            "exit_open": self.exit_open,
            "identified_keys": sum(h.keys_identified for h in self.runners),
            "terminal": self.is_terminal,
            "reason": self.termination_reason,
            "winner": self.winner,
            "scores": self.scores.copy(),
        }
