"""In-Memory-Nachbau der benoetigten Discord-Endpunkte."""
import itertools
import json
import re

from discord_config.permissions import to_bits

GID = "100"
BOT = "900"


class FakeDiscord:
    def __init__(self):
        self._ids = itertools.count(1000)
        self.calls = []
        self.rate_limit_next = 0
        self.guild = {"id": GID, "name": "Testserver", "verification_level": 0,
                      "explicit_content_filter": 0, "default_message_notifications": 0,
                      "system_channel_id": None, "rules_channel_id": None,
                      "public_updates_channel_id": None, "features": []}
        self.roles = [
            self._role(GID, "@everyone", 0, ["VIEW_CHANNEL", "SEND_MESSAGES"]),
            self._role("901", "Bot", 10, ["ADMINISTRATOR"], managed=True),
        ]
        self.channels = []
        self.messages = {}

    # ------------------------------------------------------------ Aufbau
    def new_id(self):
        return str(next(self._ids))

    @staticmethod
    def _role(rid, name, position, perms=(), managed=False, color=0):
        return {"id": rid, "name": name, "position": position, "managed": managed,
                "permissions": str(to_bits(perms)), "color": color, "hoist": False,
                "mentionable": False}

    def add_role(self, name, position, perms=()):
        role = self._role(self.new_id(), name, position, perms)
        self.roles.append(role)
        return role["id"]

    def add_channel(self, name, ctype=0, parent=None, position=0, overwrites=(), topic=None):
        cid = self.new_id()
        self.channels.append({"id": cid, "name": name, "type": ctype, "parent_id": parent,
                              "position": position, "topic": topic,
                              "permission_overwrites": list(overwrites)})
        self.messages[cid] = []
        return cid

    def add_message(self, cid, content, author=BOT):
        self.messages[cid].append({"id": self.new_id(), "content": content, "author": {"id": author}})

    def by_name(self, name, ctype=None):
        return next(c for c in self.channels if c["name"] == name and (ctype is None or c["type"] == ctype))

    def role(self, name):
        return next(r for r in self.roles if r["name"] == name)

    # ------------------------------------------------------------ Transport
    def __call__(self, method, url, headers, data):
        path = url.split("/api/v10", 1)[1]
        body = json.loads(data) if data else None
        self.calls.append((method, path, body))
        if self.rate_limit_next:
            self.rate_limit_next -= 1
            return 429, json.dumps({"retry_after": 0.01}).encode()
        if headers.get("Authorization") != "Bot good":
            return 401, b'{"message": "401: Unauthorized", "code": 0}'
        for pattern, verb, handler in self.routes():
            m = re.fullmatch(pattern, path)
            if m and verb == method:
                status, result = handler(body, *m.groups())
                return status, (json.dumps(result).encode() if result is not None else b"")
        return 404, json.dumps({"message": f"no route {method} {path}"}).encode()

    def routes(self):
        g = GID
        return [
            (r"/users/@me/guilds", "GET", lambda b: (200, [{"id": g, "name": self.guild["name"]}])),
            (r"/users/@me", "GET", lambda b: (200, {"id": BOT, "username": "bot"})),
            (rf"/guilds/{g}", "GET", lambda b: (200, dict(self.guild, roles=self.roles))),
            (rf"/guilds/{g}", "PATCH", self._patch_guild),
            (rf"/guilds/{g}/members/(\d+)", "GET", lambda b, uid: (200, {"roles": ["901"]})),
            (rf"/guilds/{g}/roles", "POST", self._create_role),
            (rf"/guilds/{g}/roles", "PATCH", self._role_positions),
            (rf"/guilds/{g}/roles/(\d+)", "PATCH", self._patch_role),
            (rf"/guilds/{g}/roles/(\d+)", "DELETE", self._delete_role),
            (rf"/guilds/{g}/channels", "GET", lambda b: (200, self.channels)),
            (rf"/guilds/{g}/channels", "POST", self._create_channel),
            (rf"/guilds/{g}/channels", "PATCH", self._channel_positions),
            (r"/channels/(\d+)", "PATCH", self._patch_channel),
            (r"/channels/(\d+)", "DELETE", self._delete_channel),
            (r"/channels/(\d+)/messages\?limit=50", "GET",
             lambda b, cid: (200, list(reversed(self.messages[cid])))),
            (r"/channels/(\d+)/messages", "POST", self._post_message),
            (r"/channels/(\d+)/messages/(\d+)", "PATCH", self._edit_message),
            (r"/channels/(\d+)/messages/(\d+)", "DELETE", self._delete_message),
        ]

    # ------------------------------------------------------------ Handler
    def _patch_guild(self, body):
        self.guild.update(body)
        return 200, self.guild

    def _create_role(self, body):
        for r in self.roles:
            if r["position"] >= 1 and r["id"] != GID:
                r["position"] += 1
        role = dict(self._role(self.new_id(), "", 1), **body)
        self.roles.append(role)
        return 200, role

    def _role_positions(self, body):
        for item in body:
            self._find_role(item["id"])["position"] = item["position"]
        return 200, self.roles

    def _find_role(self, rid):
        return next(r for r in self.roles if r["id"] == rid)

    def _patch_role(self, body, rid):
        self._find_role(rid).update(body)
        return 200, self._find_role(rid)

    def _delete_role(self, body, rid):
        self.roles = [r for r in self.roles if r["id"] != rid]
        for c in self.channels:
            c["permission_overwrites"] = [o for o in c["permission_overwrites"] if o["id"] != rid]
        return 204, None

    def _create_channel(self, body):
        cid = self.add_channel(body["name"], body.get("type", 0), body.get("parent_id"),
                               body.get("position", len(self.channels)),
                               body.get("permission_overwrites", []), body.get("topic"))
        return 201, self.by_id(cid)

    def by_id(self, cid):
        return next(c for c in self.channels if c["id"] == cid)

    def _channel_positions(self, body):
        if sum(1 for item in body if "parent_id" in item) > 1:
            return 400, {"message": "Only one channel can have a parent_id modified at a time",
                         "code": 40009}
        for item in body:
            self.by_id(item["id"]).update(item)
        return 204, None

    def _patch_channel(self, body, cid):
        self.by_id(cid).update(body)
        return 200, self.by_id(cid)

    def _delete_channel(self, body, cid):
        self.channels = [c for c in self.channels if c["id"] != cid]
        self.messages.pop(cid, None)
        return 200, None

    def _post_message(self, body, cid):
        self.add_message(cid, body["content"])
        return 200, self.messages[cid][-1]

    def _edit_message(self, body, cid, mid):
        msg = next(m for m in self.messages[cid] if m["id"] == mid)
        msg["content"] = body["content"]
        return 200, msg

    def _delete_message(self, body, cid, mid):
        self.messages[cid] = [m for m in self.messages[cid] if m["id"] != mid]
        return 204, None
