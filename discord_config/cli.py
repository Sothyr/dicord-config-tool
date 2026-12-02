"""Kommandozeile.

  python -m discord_config inventory                 Ist-Zustand nach inventory.json
  python -m discord_config plan                      Aenderungen anzeigen
  python -m discord_config apply --execute           Aenderungen ausfuehren
  python -m discord_config post [--execute]          Texte aus messages/ posten
  python -m discord_config reset KANAL.. [--execute] Textkanaele leeren
"""
import argparse
import json
import sys
from pathlib import Path

from .actions import Runner
from .client import DiscordClient, DiscordError
from .config import DesiredState
from .inventory import build_inventory
from .planner import Planner
from .publisher import MessagePublisher
from .resetter import ChannelResetter
from .state import GuildState


def default_config(base):
    for name in ("server.yaml", "server.yml", "desired.json"):
        if (base / name).exists():
            return base / name
    return base / "server.yaml"


def parse(argv):
    p = argparse.ArgumentParser(prog="discord_config", description=__doc__,
                                formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--dir", type=Path, default=Path.cwd(), help="Arbeitsordner, Standard: aktueller Ordner")
    p.add_argument("--config", type=Path, help="Sollzustand, Standard: server.yaml")
    p.add_argument("--env", type=Path, help="Datei mit DISCORD_BOT_TOKEN, Standard: .env")
    sub = p.add_subparsers(dest="cmd", required=True)
    sub.add_parser("inventory")
    sub.add_parser("plan")
    for name in ("apply", "post"):
        sub.add_parser(name).add_argument("--execute", action="store_true")
    reset = sub.add_parser("reset")
    reset.add_argument("channels", nargs="+")
    reset.add_argument("--execute", action="store_true")
    return p.parse_args(argv)


def main(argv=None, client=None, out=print):
    args = parse(argv if argv is not None else sys.argv[1:])
    base = args.dir
    try:
        if client is None:
            client = DiscordClient(DiscordClient.load_token(args.env or base / ".env"))
        state = GuildState.load(client)
        runner = Runner(out)

        if args.cmd == "inventory":
            target = base / "inventory.json"
            target.write_text(json.dumps(build_inventory(state), indent=2, ensure_ascii=False),
                              encoding="utf-8")
            out(f"{target.name} geschrieben: {len(state.roles)} Rollen, {len(state.channels)} Kanaele.")
            return 0

        if args.cmd in ("plan", "apply"):
            planner = Planner(state, DesiredState.from_file(args.config or default_config(base)))
            actions = planner.plan()
            if planner.unmanaged_channels:
                out("UNVERWALTET " + ", ".join(planner.unmanaged_channels))
            runner.run(actions, planner.context(client), args.cmd == "apply" and args.execute)
            return 0

        if args.cmd == "post":
            publisher = MessagePublisher(client, state, base / "messages")
            actions = publisher.plan()
            for s in publisher.skipped:
                out("UEBERSPRUNGEN " + s)
            runner.run(actions, _ctx(client, state), args.execute)
            return 0

        if args.cmd == "reset":
            resetter = ChannelResetter(state)
            actions = resetter.plan(args.channels)
            for name in resetter.missing:
                out(f"WARNUNG     Kanal {name} fehlt")
            runner.run(actions, _ctx(client, state), args.execute)
            return 0
    except (DiscordError, ValueError, FileNotFoundError, ImportError) as err:
        out(f"FEHLER      {err}")
        return 1
    return 2


def _ctx(client, state):
    from .actions import Context
    return Context(client, state.id)
