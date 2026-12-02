"""Momentaufnahme des Servers."""
from dataclasses import dataclass

CHANNEL_TYPES = {"text": 0, "voice": 2, "category": 4, "announcement": 5,
                 "stage": 13, "forum": 15}
TYPE_NAMES = {v: k for k, v in CHANNEL_TYPES.items()}


@dataclass
class GuildState:
    guild: dict
    roles: list
    channels: list
    bot_id: str
    bot_role_ids: list

    @classmethod
    def load(cls, client):
        guilds = client.get("/users/@me/guilds")
        if len(guilds) != 1:
            names = [g["name"] for g in guilds]
            raise ValueError(f"Bot ist in {len(guilds)} Servern, erwartet 1: {names}")
        gid = guilds[0]["id"]
        guild = client.get(f"/guilds/{gid}")
        channels = client.get(f"/guilds/{gid}/channels")
        me = client.get("/users/@me")
        member = client.get(f"/guilds/{gid}/members/{me['id']}")
        return cls(guild, guild["roles"], channels, me["id"], member["roles"])

    @property
    def id(self):
        return self.guild["id"]

    @property
    def bot_top(self):
        return max(r["position"] for r in self.roles if r["id"] in self.bot_role_ids)

    def role_name(self, role_id):
        return next((r["name"] for r in self.roles if r["id"] == role_id), None)

    def channel(self, channel_id):
        return next((c for c in self.channels if c["id"] == channel_id), None)
