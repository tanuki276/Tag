"""Reproducible balance checks using game events, independent of the video renderer."""

from collections import Counter
from statistics import mean


class SimulationEvaluator:
    def __init__(self):
        self.history = []

    def record_step(self, result):
        self.history.append(result)

    def generate_final_report(self):
        if not self.history:
            return {"error": "NO_HISTORY_DATA"}
        final = self.history[-1]
        events = Counter(e.kind for step in self.history for e in step.events)
        tactics = Counter(
            i.metadata.get("mode", "wait") for step in self.history for i in step.intents.values()
        )
        players = [a for a in final.snapshot.values() if not a["is_oni"]]
        total = len(players) + events["convert"]
        escaped = sum(a["escaped"] for a in players)
        remaining = sum(a["alive"] and not a["escaped"] and not a["frozen"] for a in players)
        return {
            "turn_count": final.turn,
            "termination_reason": final.termination_reason,
            "winner": final.winner,
            "scores": final.scores,
            "total_captures": sum(events[k] for k in ("tag", "convert", "found", "freeze")),
            "survival_rate": (remaining + escaped) / total if total else 0,
            "escape_rate": escaped / total if total else 0,
            "field_survival_rate": remaining / total if total else 0,
            "events": dict(events),
            "tactics": dict(tactics),
        }


def measure(mode, start_seed, count, balance="balanced"):
    from pkg.replay import simulate

    reports = [
        simulate(mode, seed, balance=balance).report
        for seed in range(start_seed, start_seed + count)
    ]
    return {
        "mode": mode,
        "start_seed": start_seed,
        "matches": count,
        "balance": balance,
        "wins": dict(Counter(r["winner"] for r in reports)),
        "mean_turns": round(mean(r["turn_count"] for r in reports), 2),
        "mean_captures": round(mean(r["total_captures"] for r in reports), 2),
        "events": dict(sum((Counter(r["events"]) for r in reports), Counter())),
    }
