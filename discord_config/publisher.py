"""Texte aus einem Ordner in Kanaele posten. Idempotent."""
from pathlib import Path

from .actions import Action

PLACEHOLDER = "EINTRAGEN]"
SEPARATOR = "\n---\n"
LIMIT = 2000


class MessagePublisher:
    """<ordner>/<kanalname>.md wird in den Kanal gepostet.
    Eine Zeile '---' trennt Nachrichten. Bestehende Bot-Nachrichten werden bearbeitet."""

    def __init__(self, client, state, directory):
        self.client = client
        self.state = state
        self.directory = Path(directory)
        self.skipped = []

    @staticmethod
    def split(text):
        parts = [p.strip() for p in text.replace("\r\n", "\n").split(SEPARATOR) if p.strip()]
        for p in parts:
            if len(p) > LIMIT:
                raise ValueError(f"Nachricht hat {len(p)} Zeichen, Limit ist {LIMIT}")
        return parts

    def plan(self):
        actions = []
        for path in sorted(self.directory.glob("*.md")):
            text = path.read_text(encoding="utf-8")
            if PLACEHOLDER in text:
                self.skipped.append(f"{path.name}: Platzhalter offen")
                continue
            channel = next((c for c in self.state.channels
                            if c["name"] == path.stem and c["type"] in (0, 5)), None)
            if channel is None:
                self.skipped.append(f"{path.name}: Kanal fehlt")
                continue
            actions += self._plan_channel(channel, self.split(text))
        return actions

    def _plan_channel(self, channel, parts):
        cid, name = channel["id"], channel["name"]
        history = self.client.get(f"/channels/{cid}/messages?limit=50")
        own = [m for m in reversed(history) if m["author"]["id"] == self.state.bot_id]
        actions = []
        for i, content in enumerate(parts):
            body = {"content": content, "allowed_mentions": {"parse": []}}
            if i < len(own):
                if own[i]["content"] != content:
                    actions.append(Action(f"#{name} Nachricht {i + 1} bearbeiten",
                                          lambda ctx, m=own[i]["id"], b=body: ctx.client.patch(
                                              f"/channels/{cid}/messages/{m}", b)))
            else:
                actions.append(Action(f"#{name} Nachricht {i + 1} posten",
                                      lambda ctx, b=body: ctx.client.post(f"/channels/{cid}/messages", b)))
        for m in own[len(parts):]:
            actions.append(Action(f"#{name} ueberzaehlige Bot-Nachricht loeschen",
                                  lambda ctx, mid=m["id"]: ctx.client.delete(f"/channels/{cid}/messages/{mid}")))
        return actions
