import unittest

from discord_config.actions import Context, Runner
from discord_config.resetter import ChannelResetter

from .helpers import load, make_client


class ResetterTest(unittest.TestCase):
    def test_reset_recreates_empty_channel(self):
        fake, client = make_client()
        cat = fake.add_channel("ÖFFENTLICH", 4)
        old = fake.add_channel("allgemein", 0, cat, 3, [{"id": "100", "type": 0, "allow": "0", "deny": "1024"}], "Thema")
        fake.add_message(old, "alt", author="5")
        fake.guild["system_channel_id"] = old

        resetter = ChannelResetter(load(client))
        actions = resetter.plan(["allgemein", "fehlt"])
        Runner(out=lambda s: None).run(actions, Context(client, "100"), True)

        new = fake.by_name("allgemein")
        self.assertNotEqual(new["id"], old)
        self.assertEqual(fake.messages[new["id"]], [])
        self.assertEqual((new["parent_id"], new["topic"], new["position"]), (cat, "Thema", 3))
        self.assertEqual(new["permission_overwrites"][0]["deny"], "1024")
        self.assertEqual(fake.guild["system_channel_id"], new["id"])
        self.assertEqual(resetter.missing, ["fehlt"])

    def test_plan_only_changes_nothing(self):
        fake, client = make_client()
        cid = fake.add_channel("allgemein")
        actions = ChannelResetter(load(client)).plan(["allgemein"])
        Runner(out=lambda s: None).run(actions, Context(client, "100"), False)
        self.assertEqual(fake.by_name("allgemein")["id"], cid)
