import json
import tempfile
import unittest
from pathlib import Path

from discord_config.config import DesiredState

MINIMAL = {"roles": [{"name": "A", "from": ["123"]}],
           "categories": [{"name": "C", "channels": [{"name": "x", "from": ["456", "name"]}]}],
           "delete_channels": ["789"]}


class ConfigTest(unittest.TestCase):
    def test_reserved_ids_only_numeric(self):
        self.assertEqual(DesiredState.from_dict(MINIMAL).reserved_ids, {"123", "456", "789"})

    def test_unknown_permission_rejected(self):
        bad = dict(MINIMAL, roles=[{"name": "A", "permissions": ["NOPE"]}])
        with self.assertRaises(ValueError):
            DesiredState.from_dict(bad)

    def test_unknown_channel_type_rejected(self):
        bad = dict(MINIMAL, categories=[{"name": "C", "channels": [{"name": "x", "type": "pigeon"}]}])
        with self.assertRaises(ValueError):
            DesiredState.from_dict(bad)

    def test_json_and_yaml_give_same_result(self):
        with tempfile.TemporaryDirectory() as d:
            j = Path(d) / "s.json"
            j.write_text(json.dumps(MINIMAL), encoding="utf-8")
            from_json = DesiredState.from_file(j)
            try:
                import yaml
            except ImportError:
                self.skipTest("pyyaml nicht installiert")
            y = Path(d) / "s.yaml"
            y.write_text(yaml.safe_dump(MINIMAL), encoding="utf-8")
            self.assertEqual(DesiredState.from_file(y), from_json)


class YamlNumbersTest(unittest.TestCase):
    def test_unquoted_ids_become_strings(self):
        state = DesiredState.from_dict({"roles": [{"name": "A", "from": [123]}],
                                        "categories": [], "delete_roles": [456]})
        self.assertEqual(state.roles[0].sources, ("123",))
        self.assertEqual(state.reserved_ids, {"123", "456"})
