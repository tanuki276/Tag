from pkg.engine.mediator import InformationMediator
from pkg.engine.resolver import ActionResolver


class SimulationCore:
    def __init__(self, state, config, learning_cfg):
        self.state = state
        self.config = config
        self.learning_cfg = learning_cfg
        self.mediator = InformationMediator(config, learning_cfg)
        self.resolver = ActionResolver(config, learning_cfg)

    def get_snapshot(self):
        return self.state.get_snapshot()

    def step(self):
        if self.state.is_terminal:
            raise RuntimeError("This match has already ended")
        views = self.mediator.get_local_views(self.state)
        intents = {key: self.state.actor_data[key].decide(view) for key, view in views.items()}
        resolved = self.resolver.resolve(intents, self.state)
        self.state.apply(resolved)
        self._record_cover(views, intents)
        return self.state.export_step_result(intents, resolved)

    def _record_cover(self, views, intents):
        """Credit a screen only when the runner actually breaks a direct line of sight.

        Check both the original and new hunter position so that the hunter simply
        turning a corner or leaving visual range cannot earn a false success.
        """
        state = self.state
        for name, intent in intents.items():
            if intent.metadata.get("mode") != "break_sight":
                continue
            runner = state.actor_data[name]
            if not runner.active or runner.frozen or runner.is_oni or runner.pos == runner.prev_pos:
                continue
            for old in views[name].actors:
                if not old.is_oni:
                    continue
                hunter = state.actor_data[old.a_id]
                if not state.nav.has_los(runner.pos, old.pos) and not state.nav.has_los(
                    runner.pos, hunter.pos
                ):
                    state.emit("cover", runner, hunter)
                    break

    def run(self):
        results = []
        while not self.state.is_terminal:
            results.append(self.step())
        return results
