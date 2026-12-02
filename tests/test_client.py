import tempfile
import unittest
from pathlib import Path

from discord_config.client import DiscordClient, DiscordError

from .fake_discord import FakeDiscord


class ClientTest(unittest.TestCase):
    def test_retries_after_rate_limit(self):
        fake = FakeDiscord()
        fake.rate_limit_next = 2
        waits = []
        client = DiscordClient("good", transport=fake, sleep=waits.append)
        self.assertEqual(client.get("/users/@me")["id"], "900")
        self.assertEqual(len(waits), 2)

    def test_gives_up_after_max_retries(self):
        fake = FakeDiscord()
        fake.rate_limit_next = 99
        client = DiscordClient("good", transport=fake, sleep=lambda s: None, max_retries=3)
        with self.assertRaises(DiscordError):
            client.get("/users/@me")

    def test_bad_token_raises_401(self):
        client = DiscordClient("bad", transport=FakeDiscord())
        with self.assertRaises(DiscordError) as err:
            client.get("/users/@me")
        self.assertEqual(err.exception.status, 401)

    def test_load_token_handles_bom_and_quotes(self):
        with tempfile.TemporaryDirectory() as d:
            env = Path(d) / ".env"
            env.write_text('﻿OTHER=1\nDISCORD_BOT_TOKEN="abc.def"\n', encoding="utf-8")
            self.assertEqual(DiscordClient.load_token(env), "abc.def")

    def test_load_token_missing(self):
        with tempfile.TemporaryDirectory() as d:
            env = Path(d) / ".env"
            env.write_text("X=1\n", encoding="utf-8")
            with self.assertRaises(ValueError):
                DiscordClient.load_token(env)
