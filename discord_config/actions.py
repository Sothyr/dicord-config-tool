"""Geplante Aenderungen und ihre Ausfuehrung."""
from dataclasses import dataclass, field
from typing import Callable


@dataclass
class Context:
    client: object
    guild_id: str
    role_ids: dict = field(default_factory=dict)
    channel_ids: dict = field(default_factory=dict)


@dataclass
class Action:
    description: str
    run: Callable[[Context], None]


class Runner:
    def __init__(self, out=print):
        self.out = out

    def run(self, actions, ctx, execute):
        prefix = "AUSFUEHREN  " if execute else "PLAN        "
        for action in actions:
            self.out(prefix + action.description)
            if execute:
                action.run(ctx)
        if execute:
            self.out(f"\n{len(actions)} Schritte ausgefuehrt.")
        else:
            self.out(f"\n{len(actions)} Schritte. Nichts geaendert. Mit --execute ausfuehren.")
