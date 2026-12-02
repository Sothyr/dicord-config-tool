"""Vergleicht Ist und Soll und erzeugt Aktionen."""
from .actions import Action, Context
from .permissions import to_bits

TEXT_LIKE = (0, 5)


class Matcher:
    """Ordnet Soll-Eintraege bestehenden Objekten zu. IDs gewinnen vor Namen."""

    def __init__(self, items, reserved):
        self.items = items
        self.reserved = reserved
        self.used = set()

    def claim(self, names, accept=lambda item: True):
        free = [i for i in self.items if i["id"] not in self.used and accept(i)]
        hit = next((i for n in names for i in free if i["id"] == n), None)
        if hit is None:
            hit = next((i for n in names for i in free
                        if i["id"] not in self.reserved and i["name"].lower() == n.lower()), None)
        if hit is not None:
            self.used.add(hit["id"])
        return hit

    def unused(self):
        return [i for i in self.items if i["id"] not in self.used]


class Planner:
    def __init__(self, state, desired):
        self.state = state
        self.desired = desired
        self.gid = state.id
        self.actions = []
        self.known_roles = {"@everyone": self.gid}
        self.role_matcher = Matcher([r for r in state.roles if not r["managed"] and r["id"] != self.gid],
                                    desired.reserved_ids)
        self.channel_matcher = Matcher(state.channels, desired.reserved_ids)
        self.layout_changed = False
        self.existing_ids = {}

    def context(self, client):
        return Context(client, self.gid, dict(self.known_roles))

    def plan(self):
        self.actions = []
        self._everyone()
        self._roles()
        self._channels()
        self._guild()
        return self.actions

    @property
    def unmanaged_channels(self):
        return [c["name"] for c in self.channel_matcher.unused()]

    def _add(self, description, run):
        self.actions.append(Action(description, run))

    # ------------------------------------------------------------ Rollen
    def _everyone(self):
        perms = self.desired.everyone_permissions
        if perms is None:
            return
        bits = str(to_bits(perms))
        current = next(r for r in self.state.roles if r["id"] == self.gid)
        if current["permissions"] != bits:
            self._add("@everyone: Basisrechte setzen",
                      lambda ctx: ctx.client.patch(f"/guilds/{self.gid}/roles/{self.gid}",
                                                   {"permissions": bits}))

    def _roles(self):
        bot_top = self.state.bot_top
        for spec in self.desired.roles:
            body = spec.body()
            cur = self.role_matcher.claim([spec.name, *spec.sources])
            if cur is None:
                self._add(f"Rolle anlegen: {spec.name}", self._create_role(spec.name, body))
                continue
            self.known_roles[spec.name] = cur["id"]
            diff = [k for k in body if str(cur.get(k)) != str(body[k])]
            if not diff:
                continue
            if cur["position"] >= bot_top:
                raise ValueError(f"Rolle {cur['name']} liegt ueber dem Bot. Bot-Rolle nach oben ziehen.")
            self._add(f"Rolle aendern: {cur['name']} -> {spec.name} ({', '.join(diff)})",
                      lambda ctx, rid=cur["id"], b=body: ctx.client.patch(
                          f"/guilds/{self.gid}/roles/{rid}", b))
        for ref in self.desired.delete_roles:
            cur = self.role_matcher.claim([ref])
            if cur:
                self._add(f"Rolle LOESCHEN: {cur['name']}",
                          lambda ctx, rid=cur["id"]: ctx.client.delete(f"/guilds/{self.gid}/roles/{rid}"))
        self._role_order(bot_top)

    def _create_role(self, name, body):
        def run(ctx):
            ctx.role_ids[name] = ctx.client.post(f"/guilds/{self.gid}/roles", body)["id"]
        return run

    def _role_order(self, bot_top):
        names = [s.name for s in self.desired.roles]
        if all(n in self.known_roles for n in names):
            pos = {r["id"]: r["position"] for r in self.state.roles}
            current = sorted(names, key=lambda n: -pos[self.known_roles[n]])
            if current == names:
                return

        def run(ctx):
            ctx.client.patch(f"/guilds/{self.gid}/roles", [
                {"id": ctx.role_ids[n], "position": max(1, bot_top - 1 - i)}
                for i, n in enumerate(names)])
        self._add("Rollen-Reihenfolge setzen", run)

    # ------------------------------------------------------------ Overwrites
    def _overwrites_equal(self, current, spec):
        if any(o["type"] != 0 for o in current):
            return False
        if any(t not in self.known_roles for t in spec):
            return False
        want = sorted((self.known_roles[t], *ow.bits()) for t, ow in spec.items())
        have = sorted((o["id"], str(o["allow"]), str(o["deny"])) for o in current)
        return want == have

    @staticmethod
    def _resolve(spec, ctx):
        out = []
        for target, ow in spec.items():
            if target not in ctx.role_ids:
                raise ValueError(f"Unbekannte Rolle in Overwrite: {target}")
            allow, deny = ow.bits()
            out.append({"id": ctx.role_ids[target], "type": 0, "allow": allow, "deny": deny})
        return out

    def _check_targets(self, spec):
        names = {"@everyone", *(r.name for r in self.desired.roles)}
        unknown = [t for t in spec if t not in names]
        if unknown:
            raise ValueError(f"Unbekannte Rolle in Overwrite: {unknown}")

    # ------------------------------------------------------------ Kanaele
    def _channels(self):
        for cat in self.desired.categories:
            self._check_targets(cat.overwrites)
            cur = self.channel_matcher.claim([cat.name, *cat.sources], lambda c: c["type"] == 4)
            key = f"cat:{cat.name}"
            if cur is None:
                self.layout_changed = True
                self._add(f"Kategorie anlegen: {cat.name}", self._create_category(cat, key))
                cat_id = None
            else:
                cat_id = cur["id"]
                self.existing_ids[key] = cat_id
                body = {}
                if cur["name"] != cat.name:
                    body["name"] = cat.name
                if not self._overwrites_equal(cur.get("permission_overwrites", []), cat.overwrites):
                    body["permission_overwrites"] = cat.overwrites
                if body:
                    self._add(f"Kategorie aendern: {cur['name']} -> {cat.name} ({', '.join(body)})",
                              self._patch_channel(cur["id"], body, None))
            for ch in cat.channels:
                self._channel(cat, ch, key, cat_id)
        for ref in self.desired.delete_channels:
            cur = self.channel_matcher.claim([ref])
            if cur:
                self._add(f"Kanal LOESCHEN: {cur['name']}",
                          lambda ctx, cid=cur["id"]: ctx.client.delete(f"/channels/{cid}"))
        self._channel_order()

    def _id(self, ctx, key):
        return ctx.channel_ids.get(key) or self.existing_ids.get(key)

    def _create_category(self, cat, key):
        def run(ctx):
            body = {"name": cat.name, "type": 4,
                    "permission_overwrites": self._resolve(cat.overwrites, ctx)}
            ctx.channel_ids[key] = ctx.client.post(f"/guilds/{self.gid}/channels", body)["id"]
        return run

    def _patch_channel(self, cid, body, parent_key):
        def run(ctx):
            b = dict(body)
            if "permission_overwrites" in b:
                b["permission_overwrites"] = self._resolve(b["permission_overwrites"], ctx)
            if parent_key:
                b["parent_id"] = self._id(ctx, parent_key)
            ctx.client.patch(f"/channels/{cid}", b)
        return run

    def _channel(self, cat, ch, cat_key, cat_id):
        ows = ch.overwrites if ch.overwrites is not None else cat.overwrites
        self._check_targets(ows)
        accept = (lambda c: c["type"] in TEXT_LIKE) if ch.type_id == 0 else (lambda c: c["type"] == ch.type_id)
        cur = self.channel_matcher.claim([ch.name, *ch.sources], accept)
        key = f"{cat.name}/{ch.name}"
        label = f"{cat.name}/{ch.name}"
        if cur is None:
            self.layout_changed = True

            def create(ctx):
                body = {"name": ch.name, "type": ch.type_id, "parent_id": self._id(ctx, cat_key),
                        "permission_overwrites": self._resolve(ows, ctx)}
                if ch.topic is not None and not ch.is_voice:
                    body["topic"] = ch.topic
                ctx.channel_ids[key] = ctx.client.post(f"/guilds/{self.gid}/channels", body)["id"]
            self._add(f"Kanal anlegen: {label} ({ch.type})", create)
            return
        self.existing_ids[key] = cur["id"]
        body = {}
        parent_key = None
        if cur["name"] != ch.name:
            body["name"] = ch.name
        if cat_id is None or cur.get("parent_id") != cat_id:
            parent_key = cat_key
            self.layout_changed = True
        if ch.topic is not None and not ch.is_voice and (cur.get("topic") or "") != ch.topic:
            body["topic"] = ch.topic
        if not self._overwrites_equal(cur.get("permission_overwrites", []), ows):
            body["permission_overwrites"] = ows
        if body or parent_key:
            fields = list(body) + (["parent_id"] if parent_key else [])
            self._add(f"Kanal aendern: {cur['name']} -> {label} ({', '.join(fields)})",
                      self._patch_channel(cur["id"], body, parent_key))

    def _channel_order(self):
        cats = self.desired.categories
        if not self.layout_changed and self._order_matches():
            return

        def run(ctx):
            payload = []
            for i, cat in enumerate(cats):
                payload.append({"id": self._id(ctx, f"cat:{cat.name}"), "position": i})
                for j, ch in enumerate(cat.channels):
                    payload.append({"id": self._id(ctx, f"{cat.name}/{ch.name}"), "position": j})
            # parent_id wird pro Kanal gesetzt. Discord erlaubt hier nur einen Wechsel pro Aufruf.
            ctx.client.patch(f"/guilds/{self.gid}/channels", [p for p in payload if p["id"]])
        self._add("Kanal-Reihenfolge setzen", run)

    def _order_matches(self):
        ids = self.existing_ids
        pos = {c["id"]: c["position"] for c in self.state.channels}
        cat_ids = [ids.get(f"cat:{c.name}") for c in self.desired.categories]
        if None in cat_ids or sorted(cat_ids, key=pos.get) != cat_ids:
            return False
        for cat in self.desired.categories:
            for voice in (False, True):
                want = [ids.get(f"{cat.name}/{ch.name}") for ch in cat.channels if ch.is_voice == voice]
                if None in want or sorted(want, key=pos.get) != want:
                    return False
        return True

    # ------------------------------------------------------------ Server
    def _guild(self):
        g = self.desired.guild_settings
        body = {k: v for k, v in g.items() if self.state.guild.get(k) != v}
        if body:
            self._add(f"Server-Einstellungen: {body}",
                      lambda ctx: ctx.client.patch(f"/guilds/{self.gid}", body))
