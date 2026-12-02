# discord-config-tool

Discord-Server als Code. Rollen, Kategorien, Kanäle und Rechte stehen in einer YAML-Datei. Das Tool vergleicht sie mit dem Server und zeigt, was sich ändert. Erst mit `--execute` wird etwas geändert.

- Bestehende Rollen und Kanäle werden übernommen und umbenannt, nicht neu angelegt.
- Jeder Lauf ist idempotent. Ein zweiter Lauf ändert nichts.
- Texte für Regel- und Info-Kanäle kommen aus Markdown-Dateien.
- Textkanäle lassen sich leeren.
- Läuft mit Python 3.9+. Einzige Abhängigkeit ist PyYAML.

## Inhalt

1. [Installation](#installation)
2. [Bot anlegen](#bot-anlegen)
3. [Ablauf](#ablauf)
4. [Konfiguration](#konfiguration)
5. [Texte posten](#texte-posten)
6. [Kanäle leeren](#kanäle-leeren)
7. [Grenzen](#grenzen)
8. [Entwicklung](#entwicklung)

## Installation

```bash
git clone https://github.com/Sothyr/dicord-config-tool.git
cd dicord-config-tool
pip install -r requirements.txt
```

Oder als Befehl `discord-config`:

```bash
pip install git+https://github.com/Sothyr/dicord-config-tool.git
```

## Bot anlegen

1. Öffne das [Discord Developer Portal](https://discord.com/developers/applications) und klicke auf **New Application**.
2. Gehe links auf **Bot**. Klicke **Reset Token** und kopiere den Token. Er wird nur einmal angezeigt.
3. Schalte **Public Bot** aus. Dann kann nur du ihn einladen.
4. Gehe auf **OAuth2**, dann **URL Generator**. Wähle Scope `bot` und Berechtigung `Administrator`.
5. Öffne die erzeugte URL und lade den Bot auf deinen Server ein.
6. Zieh die Rolle des Bots in den Servereinstellungen ganz nach oben. Rollen über dem Bot kann er nicht ändern.
7. Leg im Arbeitsordner eine `.env` an:

```
DISCORD_BOT_TOKEN=dein_token
```

Der Token ist ein Passwort. Die `.env` steht in `.gitignore`. Committe sie nie.

> Der Bot muss in genau einem Server sein. Sonst bricht das Tool ab.

## Ablauf

Alle Befehle laufen im Arbeitsordner. Er enthält `.env`, `server.yaml` und optional `messages/`. Mit `--dir` geht auch ein anderer Ordner.

```bash
# 1. Ist-Zustand auslesen. Schreibt inventory.json mit allen IDs.
python -m discord_config inventory

# 2. server.yaml schreiben. Vorlage: examples/server.example.yaml

# 3. Änderungen ansehen. Ändert nichts.
python -m discord_config plan

# 4. Ausführen
python -m discord_config apply --execute

# 5. Texte posten
python -m discord_config post --execute
```

Die Ausgabe von `plan` sieht so aus:

```
PLAN        Rolle anlegen: Mitglied
PLAN        Rolle aendern: Fantasyheld -> Spielgruppe (name, permissions)
PLAN        Rolle LOESCHEN: Alt
PLAN        Kategorie aendern: General -> ÖFFENTLICH (name, permission_overwrites)
PLAN        Kanal anlegen: MITGLIEDER/Spieltisch (voice)
UNVERWALTET server-hub
```

`UNVERWALTET` sind Kanäle, die nicht in der Konfiguration stehen. Sie bleiben unverändert.

## Konfiguration

Vollständiges Beispiel: [`examples/server.example.yaml`](examples/server.example.yaml). Statt YAML geht auch JSON mit derselben Struktur. Gesucht wird in dieser Reihenfolge: `server.yaml`, `server.yml`, `desired.json`. Eine andere Datei wählst du mit `--config`.

### Rollen

```yaml
roles:                          # von oben nach unten
  - name: Vorstand
    color: "#c0392b"
    hoist: true                 # eigene Gruppe in der Mitgliederliste
    mentionable: true
    permissions: [ADMINISTRATOR]
  - name: Spielgruppe
    from: ["692346427216756857"]  # bestehende Rolle übernehmen und umbenennen

delete_roles: ["990686927797751929"]
```

### Kategorien und Kanäle

```yaml
categories:
  - name: MITGLIEDER
    from: [Online Games]          # bestehende Kategorie übernehmen
    overwrites:                   # gelten für alle Kanäle darin
      "@everyone": {deny: [VIEW_CHANNEL]}
      Mitglied: {allow: [VIEW_CHANNEL]}
    channels:
      - {name: mitglieder-chat, topic: Nur für Mitglieder, from: [taverne]}
      - name: Spieltisch
        type: voice               # text, voice, announcement, forum, stage
        overwrites:               # ersetzt die der Kategorie
          "@everyone": {allow: [VIEW_CHANNEL], deny: [CONNECT]}
          Mitglied: {allow: [VIEW_CHANNEL, CONNECT, MOVE_MEMBERS]}

delete_channels: ["1369593027785654343"]
```

### Zuordnung über `from`

`from` nennt bestehende Objekte, die übernommen werden. Erlaubt sind IDs und Namen.

- **IDs gewinnen.** Eine ID in `from` oder in einer Löschliste gehört genau diesem Eintrag. Kein anderer Eintrag greift sie über den Namen.
- **Nimm IDs, wenn Namen doppelt vorkommen.** Zum Beispiel zwei Kanäle namens `taverne`.
- IDs findest du in `inventory.json`. Schreib sie in Anführungszeichen.

### Rechte

Die Namen entsprechen den [Discord-Permission-Flags](https://docs.discord.com/developers/topics/permissions), zum Beispiel `VIEW_CHANNEL`, `SEND_MESSAGES`, `CONNECT` oder `MOVE_MEMBERS`. Unbekannte Namen brechen mit einer Fehlermeldung ab.

- `everyone_permissions` setzt die Grundrechte aller.
- `permissions` einer Rolle gilt serverweit.
- `overwrites` gelten pro Kategorie oder Kanal. `allow` erlaubt, `deny` verbietet.
- `overwrites: {}` entfernt alle Overwrites.
- Overwrites für einzelne Personen werden entfernt. Das Tool verwaltet nur Rollen.

### Server

```yaml
guild:
  verification_level: 1             # 0 keine, 1 E-Mail, 2 fünf Minuten, 3 zehn Minuten, 4 Telefon
  explicit_content_filter: 2        # 0 aus, 1 ohne Rolle, 2 alle
  default_message_notifications: 1  # 0 alle Nachrichten, 1 nur Erwähnungen
```

## Texte posten

Lege `messages/<kanalname>.md` an. Eine Zeile mit `---` trennt einzelne Nachrichten. Eine Nachricht darf höchstens 2000 Zeichen haben.

```bash
python -m discord_config post            # ansehen
python -m discord_config post --execute  # posten
```

- Bereits gepostete Bot-Nachrichten werden bearbeitet, nicht doppelt gepostet.
- Überzählige Bot-Nachrichten werden gelöscht. Nachrichten von Menschen bleiben.
- Steht `EINTRAGEN]` im Text, zum Beispiel `[TERMIN EINTRAGEN]`, wird die Datei übersprungen.
- Erwähnungen wie `@everyone` pingen niemanden.

## Kanäle leeren

```bash
python -m discord_config reset allgemein mitglieder-chat            # ansehen
python -m discord_config reset allgemein mitglieder-chat --execute  # ausführen
```

Der Kanal wird mit Name, Thema, Kategorie, Position und Rechten neu angelegt. Danach wird der alte gelöscht. Verweist der Server auf ihn, etwa als Systemkanal, wird der Verweis umgestellt.

**Das ist endgültig.** Nachrichten, Anhänge, Pins und Threads sind weg. Links auf alte Nachrichten funktionieren nicht mehr.

## Grenzen

- **Community-Modus, Onboarding und Regelbestätigung** beim Beitritt richtest du in den Servereinstellungen ein. Die öffentliche API deckt sie nicht vollständig ab.
- **Gäste in Sprachkanäle ziehen:** Das Beispiel nutzt `MOVE_MEMBERS` für Mitglieder. Damit können sie auch andere verschieben oder trennen. Teste das Verhalten auf deinem Server.
- **Rollen über dem Bot** kann der Bot nicht ändern. Das Tool bricht dann mit einem Hinweis ab.
- Verwaltet werden nur Text-, Sprach-, Ankündigungs-, Forum- und Stage-Kanäle.

## Entwicklung

```bash
python -m unittest discover -s . -p "test_*.py" -v
```

Die Tests laufen gegen einen nachgebauten Discord-Server in `tests/fake_discord.py`. Sie brauchen kein Netz und keinen Token.

| Modul | Aufgabe |
|---|---|
| `client.py` | REST-Client mit Rate-Limit-Behandlung |
| `state.py` | Momentaufnahme des Servers |
| `config.py` | Lädt und prüft YAML oder JSON |
| `planner.py` | Vergleicht Ist und Soll und plant die Schritte |
| `actions.py` | Führt geplante Schritte aus oder zeigt sie nur an |
| `publisher.py` | Postet und aktualisiert Texte |
| `resetter.py` | Leert Textkanäle |
| `inventory.py` | Schreibt `inventory.json` |
| `cli.py` | Kommandozeile |
