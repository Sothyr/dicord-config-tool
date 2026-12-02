"""Sollzustand aus desired.json."""
import json
from dataclasses import dataclass, field
from pathlib import Path
from typing import Optional

from .permissions import to_bits
from .state import CHANNEL_TYPES


@dataclass(frozen=True)
class Overwrite:
    allow: tuple = ()
    deny: tuple = ()

    def __post_init__(self):
        to_bits(self.allow)
        to_bits(self.deny)

    def bits(self):
        return str(to_bits(self.allow)), str(to_bits(self.deny))


def _refs(values):
    """IDs koennen in YAML ohne Anfuehrungszeichen als Zahl ankommen."""
    return tuple(str(v) for v in values or ())


def _overwrites(raw):
    if raw is None:
        return None
    return {target: Overwrite(tuple(o.get("allow", ())), tuple(o.get("deny", ())))
            for target, o in raw.items()}


@dataclass
class RoleSpec:
    name: str
    color: str = "#000000"
    hoist: bool = False
    mentionable: bool = False
    permissions: tuple = ()
    sources: tuple = ()

    def __post_init__(self):
        to_bits(self.permissions)

    def body(self):
        return {"name": self.name, "permissions": str(to_bits(self.permissions)),
                "color": int(self.color.lstrip("#"), 16),
                "hoist": self.hoist, "mentionable": self.mentionable}


@dataclass
class ChannelSpec:
    name: str
    type: str = "text"
    topic: Optional[str] = None
    sources: tuple = ()
    overwrites: Optional[dict] = None

    def __post_init__(self):
        if self.type not in CHANNEL_TYPES or self.type == "category":
            raise ValueError(f"Ungueltiger Kanaltyp: {self.type}")

    @property
    def type_id(self):
        return CHANNEL_TYPES[self.type]

    @property
    def is_voice(self):
        return self.type in ("voice", "stage")


@dataclass
class CategorySpec:
    name: str
    channels: list
    overwrites: dict = field(default_factory=dict)
    sources: tuple = ()


@dataclass
class DesiredState:
    roles: list
    categories: list
    everyone_permissions: Optional[tuple] = None
    delete_roles: tuple = ()
    delete_channels: tuple = ()
    guild_settings: dict = field(default_factory=dict)

    @classmethod
    def from_dict(cls, d):
        everyone = d.get("everyone_permissions")
        if everyone is not None:
            to_bits(everyone)
        return cls(
            roles=[RoleSpec(r["name"], r.get("color", "#000000"), r.get("hoist", False),
                            r.get("mentionable", False), tuple(r.get("permissions", ())),
                            _refs(r.get("from"))) for r in d["roles"]],
            categories=[CategorySpec(
                c["name"],
                [ChannelSpec(ch["name"], ch.get("type", "text"), ch.get("topic"),
                             _refs(ch.get("from")), _overwrites(ch.get("overwrites")))
                 for ch in c["channels"]],
                _overwrites(c.get("overwrites") or {}), _refs(c.get("from")))
                for c in d["categories"]],
            everyone_permissions=tuple(everyone) if everyone is not None else None,
            delete_roles=_refs(d.get("delete_roles")),
            delete_channels=_refs(d.get("delete_channels")),
            guild_settings=dict(d.get("guild") or {}),
        )

    @classmethod
    def from_file(cls, path):
        path = Path(path)
        text = path.read_text(encoding="utf-8")
        if path.suffix in (".yaml", ".yml"):
            try:
                import yaml
            except ImportError as err:
                raise ImportError("Fuer YAML bitte installieren: pip install pyyaml") from err
            return cls.from_dict(yaml.safe_load(text))
        return cls.from_dict(json.loads(text))

    @property
    def reserved_ids(self):
        """IDs, die einem bestimmten Eintrag gehoeren und nie per Name gegriffen werden."""
        refs = [*self.delete_roles, *self.delete_channels]
        for r in self.roles:
            refs += r.sources
        for c in self.categories:
            refs += c.sources
            for ch in c.channels:
                refs += ch.sources
        return {x for x in refs if x.isdigit()}
