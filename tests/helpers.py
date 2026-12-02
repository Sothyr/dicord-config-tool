from discord_config.client import DiscordClient
from discord_config.config import DesiredState
from discord_config.state import GuildState

from .fake_discord import FakeDiscord


def make_client(fake=None):
    fake = fake or FakeDiscord()
    return fake, DiscordClient("good", transport=fake, sleep=lambda s: None)


def ow(allow=(), deny=()):
    return {"allow": list(allow), "deny": list(deny)}


def legacy_server():
    """Kleiner Altbestand wie auf einem gewachsenen Server."""
    fake = FakeDiscord()
    ids = {
        "Fantasyheld": fake.add_role("Fantasyheld", 3, ["VIEW_CHANNEL", "MANAGE_MESSAGES"]),
        "Gast": fake.add_role("Gast", 2),
        "Alt": fake.add_role("Alt", 1),
    }
    general = fake.add_channel("General", 4, position=0)
    ids["general"] = fake.add_channel("general", 0, general, 0)
    ids["Knoppers"] = fake.add_channel("Knoppers", 2, general, 0)
    rpg = fake.add_channel("RPG-Alt", 4, position=1)
    ids["rpg-cat"] = rpg
    ids["rpg-regeln"] = fake.add_channel("regeln", 0, rpg, 0)
    ids["rpg-afk"] = fake.add_channel("afk", 2, rpg, 0)
    ids["General"] = general
    fake.guild["system_channel_id"] = ids["general"]
    return fake, ids


def desired(ids, **extra):
    data = {
        "everyone_permissions": ["VIEW_CHANNEL", "SEND_MESSAGES", "READ_MESSAGE_HISTORY", "CONNECT", "SPEAK"],
        "roles": [
            {"name": "Vorstand", "permissions": ["ADMINISTRATOR"], "hoist": True},
            {"name": "Mitglied", "color": "#2e86c1"},
            {"name": "RPG-Gruppe", "from": [ids["Fantasyheld"]]},
        ],
        "delete_roles": [ids["Gast"], ids["Alt"]],
        "categories": [
            {"name": "INFO", "overwrites": {"@everyone": ow(["VIEW_CHANNEL"], ["SEND_MESSAGES"])},
             "channels": [{"name": "regeln", "topic": "Hausregeln"}]},
            {"name": "ÖFFENTLICH", "from": [ids["General"]], "overwrites": {},
             "channels": [
                 {"name": "allgemein", "from": [ids["general"]]},
                 {"name": "Öffentlich", "type": "voice", "from": [ids["Knoppers"]]}]},
            {"name": "MITGLIEDER",
             "overwrites": {"@everyone": ow(deny=["VIEW_CHANNEL"]), "Mitglied": ow(["VIEW_CHANNEL"])},
             "channels": [
                 {"name": "mitglieder-chat"},
                 {"name": "Spieltisch", "type": "voice",
                  "overwrites": {"@everyone": ow(["VIEW_CHANNEL"], ["CONNECT"]),
                                 "Mitglied": ow(["VIEW_CHANNEL", "CONNECT", "MOVE_MEMBERS"])}}]},
            {"name": "RPG", "from": [ids["rpg-cat"]],
             "overwrites": {"@everyone": ow(deny=["VIEW_CHANNEL"]), "RPG-Gruppe": ow(["VIEW_CHANNEL"])},
             "channels": [{"name": "rpg-regeln", "from": [ids["rpg-regeln"]]}]},
        ],
        "delete_channels": [ids["rpg-afk"]],
        "guild": {"verification_level": 1},
    }
    data.update(extra)
    return DesiredState.from_dict(data)


def load(client):
    return GuildState.load(client)
