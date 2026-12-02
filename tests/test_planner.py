import unittest

from discord_config.actions import Runner
from discord_config.permissions import to_bits
from discord_config.planner import Planner

from .helpers import desired, legacy_server, load, make_client


def run(fake, ids, execute=True):
    _, client = make_client(fake)
    planner = Planner(load(client), desired(ids))
    actions = planner.plan()
    Runner(out=lambda s: None).run(actions, planner.context(client), execute)
    return planner, actions


class PlannerTest(unittest.TestCase):
    def setUp(self):
        self.fake, self.ids = legacy_server()

    def describe(self, actions):
        return [a.description for a in actions]

    def test_plan_changes_nothing(self):
        before = [c for c in self.fake.calls]
        run(self.fake, self.ids, execute=False)
        writes = [c for c in self.fake.calls[len(before):] if c[0] != "GET"]
        self.assertEqual(writes, [])

    def test_plan_content(self):
        _, actions = run(self.fake, self.ids, execute=False)
        text = self.describe(actions)
        self.assertIn("Rolle anlegen: Vorstand", text)
        self.assertIn("Rolle LOESCHEN: Gast", text)
        self.assertIn("Kanal LOESCHEN: afk", text)
        self.assertTrue(any(t.startswith("Rolle aendern: Fantasyheld -> RPG-Gruppe") for t in text))

    def test_name_does_not_steal_reserved_channel(self):
        """INFO/regeln darf nicht den per ID reservierten RPG-Kanal 'regeln' greifen."""
        _, actions = run(self.fake, self.ids, execute=False)
        self.assertIn("Kanal anlegen: INFO/regeln (text)", self.describe(actions))

    def test_apply_reaches_desired_state(self):
        run(self.fake, self.ids)
        f = self.fake
        self.assertEqual({r["name"] for r in f.roles},
                         {"@everyone", "Bot", "Vorstand", "Mitglied", "RPG-Gruppe"})
        self.assertEqual(f.role("RPG-Gruppe")["id"], self.ids["Fantasyheld"])
        self.assertEqual(f.by_name("allgemein")["id"], self.ids["general"])
        self.assertEqual(f.by_name("rpg-regeln")["id"], self.ids["rpg-regeln"])
        self.assertEqual(f.by_name("regeln")["parent_id"], f.by_name("INFO", 4)["id"])
        self.assertNotIn("afk", [c["name"] for c in f.channels])
        self.assertEqual(f.guild["verification_level"], 1)

    def test_role_order_below_bot(self):
        run(self.fake, self.ids)
        pos = {r["name"]: r["position"] for r in self.fake.roles}
        self.assertGreater(pos["Bot"], pos["Vorstand"])
        self.assertGreater(pos["Vorstand"], pos["Mitglied"])
        self.assertGreater(pos["Mitglied"], pos["RPG-Gruppe"])

    def test_voice_overwrites_use_new_role_ids(self):
        run(self.fake, self.ids)
        voice = self.fake.by_name("Spieltisch", 2)
        member = self.fake.role("Mitglied")["id"]
        ows = {o["id"]: o for o in voice["permission_overwrites"]}
        self.assertEqual(ows[member]["allow"], str(to_bits(["VIEW_CHANNEL", "CONNECT", "MOVE_MEMBERS"])))
        self.assertEqual(ows["100"]["deny"], str(to_bits(["CONNECT"])))

    def test_position_update_never_sends_parent_ids(self):
        run(self.fake, self.ids)
        bulk = [b for m, p, b in self.fake.calls if m == "PATCH" and p == "/guilds/100/channels"]
        self.assertTrue(bulk)
        self.assertTrue(all("parent_id" not in item for item in bulk[0]))

    def test_second_run_is_idempotent(self):
        run(self.fake, self.ids)
        _, actions = run(self.fake, self.ids, execute=False)
        self.assertEqual(self.describe(actions), [])

    def test_role_above_bot_raises(self):
        self.fake.role("Fantasyheld")["position"] = 50
        with self.assertRaises(ValueError):
            run(self.fake, self.ids, execute=False)

    def test_unknown_overwrite_target_raises(self):
        _, client = make_client(self.fake)
        bad = desired(self.ids)
        from discord_config.config import Overwrite
        bad.categories[0].overwrites["Geister"] = Overwrite(("VIEW_CHANNEL",))
        with self.assertRaises(ValueError):
            Planner(load(client), bad).plan()

    def test_unmanaged_channels_reported(self):
        self.fake.add_channel("server-hub", 20)
        planner, _ = run(self.fake, self.ids, execute=False)
        self.assertEqual(planner.unmanaged_channels, ["server-hub"])
