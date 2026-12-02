"""Textkanaele leeren, indem sie mit gleichen Einstellungen neu angelegt werden."""
from .actions import Action

COPY_FIELDS = ("name", "type", "topic", "parent_id", "nsfw", "rate_limit_per_user", "position")
GUILD_REFS = ("system_channel_id", "rules_channel_id", "public_updates_channel_id")


class ChannelResetter:
    def __init__(self, state):
        self.state = state
        self.missing = []

    def plan(self, names):
        actions = []
        for name in names:
            old = next((c for c in self.state.channels
                        if c["name"] == name and c["type"] in (0, 5)), None)
            if old is None:
                self.missing.append(name)
                continue
            actions.append(Action(f"#{name} leeren (neu anlegen, alten loeschen)", self._reset(old)))
        return actions

    def _reset(self, old):
        gid = self.state.id

        def run(ctx):
            body = {k: old.get(k) for k in COPY_FIELDS}
            body["permission_overwrites"] = old.get("permission_overwrites", [])
            new = ctx.client.post(f"/guilds/{gid}/channels", body)
            refs = {k: new["id"] for k in GUILD_REFS if self.state.guild.get(k) == old["id"]}
            if refs:
                ctx.client.patch(f"/guilds/{gid}", refs)
            ctx.client.delete(f"/channels/{old['id']}")
            ctx.client.patch(f"/guilds/{gid}/channels", [{"id": new["id"], "position": old["position"]}])
        return run
