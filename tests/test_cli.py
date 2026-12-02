import json
import tempfile
import unittest
from pathlib import Path

from discord_config.cli import main

from .helpers import legacy_server, make_client


class CliTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.dir = Path(self.tmp.name)
        self.fake, self.ids = legacy_server()
        _, self.client = make_client(self.fake)
        self.lines = []

    def tearDown(self):
        self.tmp.cleanup()

    def cli(self, *args):
        return main(["--dir", str(self.dir), *args], client=self.client, out=self.lines.append)

    def test_post_and_reset(self):
        (self.dir / "messages").mkdir()
        (self.dir / "messages" / "general.md").write_text("Hallo", encoding="utf-8")
        self.assertEqual(self.cli("post", "--execute"), 0)
        self.assertEqual(self.cli("reset", "general", "--execute"), 0)
        new = self.fake.by_name("general")
        self.assertEqual(self.fake.messages[new["id"]], [])

    def test_inventory_writes_file(self):
        self.assertEqual(self.cli("inventory"), 0)
        data = json.loads((self.dir / "inventory.json").read_text(encoding="utf-8"))
        self.assertIn("Fantasyheld", [r["name"] for r in data["roles"]])

    def test_apply_without_execute_is_plan(self):
        (self.dir / "desired.json").write_text(json.dumps({
            "roles": [{"name": "Neu"}], "categories": []}), encoding="utf-8")
        self.assertEqual(self.cli("apply"), 0)
        self.assertNotIn("Neu", [r["name"] for r in self.fake.roles])
        self.assertTrue(any("Rolle anlegen: Neu" in line for line in self.lines))

    def test_apply_execute(self):
        (self.dir / "desired.json").write_text(json.dumps({
            "roles": [{"name": "Neu"}], "categories": []}), encoding="utf-8")
        self.assertEqual(self.cli("apply", "--execute"), 0)
        self.assertIn("Neu", [r["name"] for r in self.fake.roles])

    def test_errors_return_1(self):
        self.assertEqual(self.cli("--config", str(self.dir / "fehlt.json"), "plan"), 1)
        self.assertTrue(self.lines[-1].startswith("FEHLER"))
