"""Schlanker REST-Client fuer die Discord-API."""
import json
import time
import urllib.error
import urllib.request
from pathlib import Path

API = "https://discord.com/api/v10"


class DiscordError(RuntimeError):
    def __init__(self, status, method, path, body):
        super().__init__(f"HTTP {status} bei {method} {path}: {body}")
        self.status = status
        self.body = body


class UrllibTransport:
    def __call__(self, method, url, headers, data):
        req = urllib.request.Request(url, data=data, method=method, headers=headers)
        try:
            with urllib.request.urlopen(req, timeout=30) as resp:
                return resp.status, resp.read()
        except urllib.error.HTTPError as err:
            return err.code, err.read()


class DiscordClient:
    def __init__(self, token, transport=None, sleep=time.sleep,
                 reason="discord-config-tool", max_retries=6):
        self.token = token
        self.transport = transport or UrllibTransport()
        self.sleep = sleep
        self.reason = reason
        self.max_retries = max_retries

    @staticmethod
    def load_token(env_path: Path) -> str:
        for line in Path(env_path).read_text(encoding="utf-8-sig").splitlines():
            key, _, value = line.partition("=")
            if key.strip() == "DISCORD_BOT_TOKEN" and value.strip():
                return value.strip().strip('"').strip("'")
        raise ValueError(f"DISCORD_BOT_TOKEN fehlt in {env_path}")

    def request(self, method, path, body=None):
        data = json.dumps(body).encode() if body is not None else None
        headers = {
            "Authorization": f"Bot {self.token}",
            "User-Agent": "DiscordBot (https://github.com/Sothyr/dicord-config-tool, 1.0)",
            "X-Audit-Log-Reason": self.reason,
        }
        if data is not None:
            headers["Content-Type"] = "application/json"
        for _ in range(self.max_retries):
            status, raw = self.transport(method, API + path, headers, data)
            if status == 429:
                retry = json.loads(raw or b"{}").get("retry_after", 1)
                self.sleep(float(retry) + 0.2)
                continue
            if status >= 400:
                raise DiscordError(status, method, path, raw.decode(errors="replace"))
            return json.loads(raw) if raw else None
        raise DiscordError(429, method, path, "Rate limit, zu viele Versuche")

    def get(self, path):
        return self.request("GET", path)

    def post(self, path, body):
        return self.request("POST", path, body)

    def patch(self, path, body):
        return self.request("PATCH", path, body)

    def delete(self, path):
        return self.request("DELETE", path)
