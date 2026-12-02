"""Ist-Zustand als lesbares Dokument."""
from .permissions import from_bits
from .state import TYPE_NAMES


def build_inventory(state):
    role_name = {r["id"]: r["name"] for r in state.roles}
    chan_name = {c["id"]: c["name"] for c in state.channels}

    def target(o):
        return role_name.get(o["id"], o["id"]) if o["type"] == 0 else f"member:{o['id']}"

    return {
        "guild": {k: state.guild.get(k) for k in (
            "id", "name", "verification_level", "explicit_content_filter",
            "default_message_notifications", "features", "rules_channel_id",
            "public_updates_channel_id", "system_channel_id")},
        "roles": [{
            "id": r["id"], "name": r["name"], "position": r["position"],
            "color": f"#{r['color']:06x}", "hoist": r["hoist"], "managed": r["managed"],
            "mentionable": r["mentionable"], "permissions": from_bits(r["permissions"]),
        } for r in sorted(state.roles, key=lambda r: -r["position"])],
        "channels": [{
            "id": c["id"], "name": c["name"], "type": TYPE_NAMES.get(c["type"], c["type"]),
            "category": chan_name.get(c.get("parent_id")), "position": c["position"],
            "topic": c.get("topic"),
            "overwrites": [{"target": target(o), "allow": from_bits(o["allow"]),
                            "deny": from_bits(o["deny"])}
                           for o in c.get("permission_overwrites", [])],
        } for c in sorted(state.channels, key=lambda c: (c["type"] != 4, c["position"]))],
    }
