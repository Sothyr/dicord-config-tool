import unittest

from discord_config.permissions import from_bits, to_bits


class PermissionsTest(unittest.TestCase):
    def test_roundtrip(self):
        names = ["CONNECT", "MOVE_MEMBERS", "VIEW_CHANNEL"]
        self.assertEqual(from_bits(to_bits(names)), names)

    def test_known_bits(self):
        self.assertEqual(to_bits(["VIEW_CHANNEL"]), 1 << 10)
        self.assertEqual(to_bits(["MOVE_MEMBERS"]), 1 << 24)

    def test_accepts_string_values(self):
        self.assertEqual(from_bits(str(1 << 3)), ["ADMINISTRATOR"])

    def test_unknown_name_raises(self):
        with self.assertRaises(ValueError):
            to_bits(["FLY"])
