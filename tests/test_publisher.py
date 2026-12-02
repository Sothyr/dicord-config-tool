import tempfile
import unittest
from pathlib import Path

from discord_config.actions import Context, Runner
from discord_config.publisher import MessagePublisher

from .helpers import load, make_client


class PublisherTest(unittest.TestCase):
    def setUp(self):
        self.fake, self.client = make_client()
        self.cid = self.fake.add_channel("regeln")
        self.tmp = tempfile.TemporaryDirectory()
        self.dir = Path(self.tmp.name)

    def tearDown(self):
        self.tmp.cleanup()

    def publish(self, execute=True):
        pub = MessagePublisher(self.client, load(self.client), self.dir)
        actions = pub.plan()
        Runner(out=lambda s: None).run(actions, Context(self.client, "100"), execute)
        return pub, actions

    def write(self, name, text):
        (self.dir / name).write_text(text, encoding="utf-8")

    def contents(self):
        return [m["content"] for m in self.fake.messages[self.cid]]

    def test_posts_parts_in_order(self):
        self.write("regeln.md", "Eins\n---\nZwei\n")
        self.publish()
        self.assertEqual(self.contents(), ["Eins", "Zwei"])

    def test_edits_instead_of_reposting(self):
        self.write("regeln.md", "Eins\n---\nZwei")
        self.publish()
        self.write("regeln.md", "Eins neu\n---\nZwei")
        _, actions = self.publish()
        self.assertEqual([a.description for a in actions], ["#regeln Nachricht 1 bearbeiten"])
        self.assertEqual(self.contents(), ["Eins neu", "Zwei"])

    def test_unchanged_text_does_nothing(self):
        self.write("regeln.md", "Eins")
        self.publish()
        _, actions = self.publish()
        self.assertEqual(actions, [])

    def test_removes_surplus_bot_messages(self):
        self.write("regeln.md", "A\n---\nB")
        self.publish()
        self.write("regeln.md", "A")
        self.publish()
        self.assertEqual(self.contents(), ["A"])

    def test_ignores_messages_of_other_users(self):
        self.fake.add_message(self.cid, "Hallo", author="5")
        self.write("regeln.md", "A")
        self.publish()
        self.assertEqual(self.contents(), ["Hallo", "A"])

    def test_skips_placeholder_and_missing_channel(self):
        self.write("regeln.md", "Termin: [TERMIN EINTRAGEN]")
        self.write("gibtsnicht.md", "x")
        pub, actions = self.publish()
        self.assertEqual(actions, [])
        self.assertEqual(len(pub.skipped), 2)

    def test_rejects_too_long_message(self):
        self.write("regeln.md", "x" * 2001)
        with self.assertRaises(ValueError):
            self.publish(execute=False)

    def test_windows_line_endings(self):
        self.assertEqual(MessagePublisher.split("A\r\n---\r\nB"), ["A", "B"])
