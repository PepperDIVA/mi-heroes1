#!/usr/bin/env python3
"""Lightweight zero-dependency HTTP API for Motto Immortal Heroes Hub & Admin Editor."""

from __future__ import annotations

import copy
import datetime
import hmac
import hashlib
import http.cookies
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
import os
from pathlib import Path
import re
import secrets
import threading
import time
from urllib.parse import urlparse

HOST = os.environ.get("MI_HOST", "127.0.0.1")
PORT = int(os.environ.get("MI_PORT", "8082"))
DATA_DIR = Path(os.environ.get("MI_DATA_DIR", "/var/www/mi-heroes/data"))
HEROES_FILE = DATA_DIR / "heroes.json"
OVERRIDES_FILE = DATA_DIR / "overrides.json"
BACKUPS_DIR = DATA_DIR / "backups"

ADMIN_PASSWORD = os.environ.get("MI_ADMIN_PASSWORD", "")
SECRET_KEY = os.environ.get("MI_SECRET_KEY", "").encode("utf-8") or secrets.token_bytes(32)

SESSION_COOKIE = "mi_admin_session"
SESSION_TTL = 86400  # 24 hours
MAX_BODY_BYTES = 256 * 1024  # 256 KB
SLUG_RE = re.compile(r"^[a-z0-9_-]{1,40}$")

ALLOWED_STR_FIELDS = {
    "nameRu",
    "tierBadge",
    "teaser",
    "roleSummary",
    "verdictLead",
    "verdictBody",
}
ALLOWED_SKILL_KEYS = {"skill1", "skill2", "skill3", "ult", "relic"}
ALLOWED_LIST_FIELDS = {"pros", "cons"}
ALLOWED_ORIGINS = {
    "https://pepperdiva.github.io",
    "https://howlingoracle.cc",
}

DATA_LOCK = threading.Lock()
RATE_LOCK = threading.Lock()
LOGIN_ATTEMPTS: dict[str, list[float]] = {}
RATE_LIMIT_MAX = 10
RATE_LIMIT_WINDOW = 300.0


def load_base_heroes() -> list[dict]:
    if not HEROES_FILE.exists():
        return []
    return json.loads(HEROES_FILE.read_text(encoding="utf-8"))


def load_overrides() -> dict[str, dict]:
    if not OVERRIDES_FILE.exists():
        return {}
    try:
        data = json.loads(OVERRIDES_FILE.read_text(encoding="utf-8"))
        return data if isinstance(data, dict) else {}
    except Exception:
        return {}


def save_overrides_atomic(overrides: dict[str, dict]) -> None:
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    BACKUPS_DIR.mkdir(parents=True, exist_ok=True)
    if OVERRIDES_FILE.exists():
        ts = datetime.datetime.now(datetime.timezone.utc).strftime("%Y%m%dT%H%M%SZ")
        backup_path = BACKUPS_DIR / f"overrides_{ts}.json"
        backup_path.write_bytes(OVERRIDES_FILE.read_bytes())
        # Keep only the 25 newest backups
        backups = sorted(BACKUPS_DIR.glob("overrides_*.json"), key=lambda p: p.name)
        for old in backups[:-25]:
            old.unlink(missing_ok=True)

    tmp_path = OVERRIDES_FILE.with_suffix(".json.tmp")
    tmp_path.write_text(json.dumps(overrides, ensure_ascii=False, indent=2), encoding="utf-8")
    os.replace(tmp_path, OVERRIDES_FILE)


def merge_hero(base: dict, override: dict | None) -> dict:
    merged = copy.deepcopy(base)
    if not override:
        return merged

    for k in ALLOWED_STR_FIELDS:
        if k in override and isinstance(override[k], str):
            merged[k] = override[k]

    if "hasGuide" in override and isinstance(override["hasGuide"], bool):
        merged["hasGuide"] = override["hasGuide"]

    if "skillTexts" in override and isinstance(override["skillTexts"], dict):
        st = dict(merged.get("skillTexts") or {})
        for sk in ALLOWED_SKILL_KEYS:
            if sk in override["skillTexts"] and isinstance(override["skillTexts"][sk], str):
                st[sk] = override["skillTexts"][sk]
        merged["skillTexts"] = st

    for lf in ALLOWED_LIST_FIELDS:
        if lf in override and isinstance(override[lf], list):
            merged[lf] = [str(item) for item in override[lf] if str(item).strip()]

    merged["isEdited"] = True
    if "updatedAt" in override:
        merged["updatedAt"] = override["updatedAt"]
    return merged


def sanitize_patch(payload: dict) -> dict:
    clean: dict = {}
    for k in ALLOWED_STR_FIELDS:
        if k in payload and isinstance(payload[k], str):
            val = payload[k].replace("\r\n", "\n").strip()
            if len(val) > 12000:
                val = val[:12000]
            clean[k] = val

    if "hasGuide" in payload and isinstance(payload["hasGuide"], bool):
        clean["hasGuide"] = payload["hasGuide"]

    if "skillTexts" in payload and isinstance(payload["skillTexts"], dict):
        st: dict[str, str] = {}
        for sk in ALLOWED_SKILL_KEYS:
            if sk in payload["skillTexts"] and isinstance(payload["skillTexts"][sk], str):
                val = payload["skillTexts"][sk].replace("\r\n", "\n").strip()
                if len(val) > 8000:
                    val = val[:8000]
                st[sk] = val
        if st:
            clean["skillTexts"] = st

    for lf in ALLOWED_LIST_FIELDS:
        if lf in payload and isinstance(payload[lf], list):
            items = []
            for item in payload[lf][:15]:
                s = str(item).strip()
                if s:
                    items.append(s[:1000])
            clean[lf] = items

    clean["updatedAt"] = datetime.datetime.now(datetime.timezone.utc).isoformat()
    return clean


def sign_token(exp_ts: int) -> str:
    msg = f"admin:{exp_ts}".encode("utf-8")
    sig = hmac.new(SECRET_KEY, msg, hashlib.sha256).hexdigest()
    return f"{exp_ts}.{sig}"


def verify_token(token: str) -> bool:
    if not token or "." not in token:
        return False
    parts = token.split(".", 1)
    if len(parts) != 2:
        return False
    try:
        exp_ts = int(parts[0])
    except ValueError:
        return False
    if exp_ts < int(time.time()):
        return False
    expected = sign_token(exp_ts)
    return hmac.compare_digest(token, expected)


def check_rate_limit(ip: str) -> bool:
    now = time.time()
    with RATE_LOCK:
        arr = [t for t in LOGIN_ATTEMPTS.get(ip, []) if now - t < RATE_LIMIT_WINDOW]
        if len(arr) >= RATE_LIMIT_MAX:
            LOGIN_ATTEMPTS[ip] = arr
            return False
        arr.append(now)
        LOGIN_ATTEMPTS[ip] = arr
        return True


class MiHeroesHandler(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"

    def log_message(self, format: str, *args) -> None:
        # Quiet clean logging to stdout for systemd journal
        print(f"[mi-heroes-api] {self.address_string()} - {format % args}", flush=True)

    def client_ip(self) -> str:
        xff = self.headers.get("X-Forwarded-For", "").split(",")[0].strip()
        xri = self.headers.get("X-Real-IP", "").strip()
        return xri or xff or self.client_address[0]

    def is_https(self) -> bool:
        return self.headers.get("X-Forwarded-Proto", "").lower() == "https"

    def cors_origin(self) -> str | None:
        origin = (self.headers.get("Origin") or "").strip().rstrip("/")
        if origin in ALLOWED_ORIGINS:
            return origin
        return None

    def is_authenticated(self) -> bool:
        auth_hdr = (self.headers.get("Authorization") or "").strip()
        if auth_hdr.lower().startswith("bearer "):
            token = auth_hdr[7:].strip()
            if verify_token(token):
                return True

        raw_cookie = self.headers.get("Cookie", "")
        if not raw_cookie:
            return False
        jar = http.cookies.SimpleCookie()
        try:
            jar.load(raw_cookie)
        except Exception:
            return False
        morsel = jar.get(SESSION_COOKIE)
        if not morsel:
            return False
        return verify_token(morsel.value)

    def send_json(self, status: int, data: object, extra_headers: list[tuple[str, str]] | None = None) -> None:
        body = json.dumps(data, ensure_ascii=False).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        origin = self.cors_origin()
        if origin:
            self.send_header("Access-Control-Allow-Origin", origin)
            self.send_header("Access-Control-Allow-Credentials", "true")
            self.send_header("Vary", "Origin")
        if extra_headers:
            for k, v in extra_headers:
                self.send_header(k, v)
        self.end_headers()
        self.wfile.write(body)

    def do_OPTIONS(self) -> None:
        self.send_response(204)
        self.send_header("Content-Length", "0")
        origin = self.cors_origin()
        if origin:
            self.send_header("Access-Control-Allow-Origin", origin)
            self.send_header("Access-Control-Allow-Credentials", "true")
            self.send_header("Access-Control-Allow-Methods", "GET, POST, PUT, DELETE, OPTIONS")
            self.send_header("Access-Control-Allow-Headers", "Content-Type, Authorization")
            self.send_header("Access-Control-Max-Age", "3600")
            self.send_header("Vary", "Origin")
        self.end_headers()

    def read_json_body(self) -> dict | None:
        try:
            length = int(self.headers.get("Content-Length", "0"))
        except ValueError:
            return None
        if length <= 0 or length > MAX_BODY_BYTES:
            return None
        raw = self.rfile.read(length)
        try:
            parsed = json.loads(raw.decode("utf-8"))
            return parsed if isinstance(parsed, dict) else None
        except Exception:
            return None

    def do_GET(self) -> None:
        path = urlparse(self.path).path.rstrip("/") or "/"

        if path == "/mi-heroes/api/health":
            with DATA_LOCK:
                count = len(load_base_heroes())
            self.send_json(200, {"ok": True, "heroes": count})
            return

        if path == "/mi-heroes/api/auth/me":
            self.send_json(200, {"authenticated": self.is_authenticated()})
            return

        if path == "/mi-heroes/api/heroes":
            with DATA_LOCK:
                base = load_base_heroes()
                overrides = load_overrides()
            merged = [merge_hero(h, overrides.get(h["slug"])) for h in base]
            self.send_json(200, {"heroes": merged})
            return

        if path.startswith("/mi-heroes/api/heroes/"):
            slug = path[len("/mi-heroes/api/heroes/"):]
            if not SLUG_RE.match(slug):
                self.send_json(400, {"error": "Invalid hero slug"})
                return
            with DATA_LOCK:
                base = load_base_heroes()
                overrides = load_overrides()
            hero = next((h for h in base if h.get("slug") == slug), None)
            if not hero:
                self.send_json(404, {"error": "Hero not found"})
                return
            self.send_json(200, {"hero": merge_hero(hero, overrides.get(slug))})
            return

        self.send_json(404, {"error": "Not found"})

    def do_POST(self) -> None:
        path = urlparse(self.path).path.rstrip("/") or "/"

        if path == "/mi-heroes/api/auth/login":
            ip = self.client_ip()
            if not check_rate_limit(ip):
                self.send_json(429, {"error": "Слишком много попыток входа. Попробуйте позже."})
                return
            if not ADMIN_PASSWORD:
                self.send_json(503, {"error": "Admin password is not configured"})
                return
            body = self.read_json_body()
            if not body or not isinstance(body.get("password"), str):
                self.send_json(400, {"error": "Password required"})
                return
            if not hmac.compare_digest(body["password"], ADMIN_PASSWORD):
                self.send_json(401, {"error": "Неверный пароль"})
                return

            exp = int(time.time()) + SESSION_TTL
            token = sign_token(exp)
            cookie = f"{SESSION_COOKIE}={token}; HttpOnly; Path=/mi-heroes; SameSite=Strict; Max-Age={SESSION_TTL}"
            if self.is_https():
                cookie += "; Secure"
            self.send_json(200, {"authenticated": True, "token": token}, [("Set-Cookie", cookie)])
            return

        if path == "/mi-heroes/api/auth/logout":
            cookie = f"{SESSION_COOKIE}=; HttpOnly; Path=/mi-heroes; SameSite=Strict; Max-Age=0"
            if self.is_https():
                cookie += "; Secure"
            self.send_json(200, {"authenticated": False}, [("Set-Cookie", cookie)])
            return

        self.send_json(404, {"error": "Not found"})

    def do_PUT(self) -> None:
        path = urlparse(self.path).path.rstrip("/") or "/"
        if not path.startswith("/mi-heroes/api/heroes/"):
            self.send_json(404, {"error": "Not found"})
            return

        if not self.is_authenticated():
            self.send_json(401, {"error": "Требуется авторизация"})
            return

        slug = path[len("/mi-heroes/api/heroes/"):]
        if not SLUG_RE.match(slug):
            self.send_json(400, {"error": "Invalid hero slug"})
            return

        body = self.read_json_body()
        if body is None:
            self.send_json(400, {"error": "Invalid JSON body"})
            return

        patch = sanitize_patch(body)
        with DATA_LOCK:
            base = load_base_heroes()
            hero = next((h for h in base if h.get("slug") == slug), None)
            if not hero:
                self.send_json(404, {"error": "Hero not found"})
                return
            overrides = load_overrides()
            existing = overrides.get(slug, {})
            # Merge patch into existing override
            for k, v in patch.items():
                if k == "skillTexts" and isinstance(v, dict):
                    st = dict(existing.get("skillTexts") or {})
                    st.update(v)
                    existing["skillTexts"] = st
                else:
                    existing[k] = v
            overrides[slug] = existing
            save_overrides_atomic(overrides)
            merged = merge_hero(hero, existing)

        self.send_json(200, {"ok": True, "hero": merged})

    def do_DELETE(self) -> None:
        path = urlparse(self.path).path.rstrip("/") or "/"
        if not (path.startswith("/mi-heroes/api/heroes/") and path.endswith("/override")):
            self.send_json(404, {"error": "Not found"})
            return

        if not self.is_authenticated():
            self.send_json(401, {"error": "Требуется авторизация"})
            return

        slug = path[len("/mi-heroes/api/heroes/"):-len("/override")]
        if not SLUG_RE.match(slug):
            self.send_json(400, {"error": "Invalid hero slug"})
            return

        with DATA_LOCK:
            base = load_base_heroes()
            hero = next((h for h in base if h.get("slug") == slug), None)
            if not hero:
                self.send_json(404, {"error": "Hero not found"})
                return
            overrides = load_overrides()
            if slug in overrides:
                overrides.pop(slug, None)
                save_overrides_atomic(overrides)

        self.send_json(200, {"ok": True, "hero": hero})


def main() -> None:
    server = ThreadingHTTPServer((HOST, PORT), MiHeroesHandler)
    print(f"mi-heroes-api listening on http://{HOST}:{PORT} (data: {DATA_DIR})", flush=True)
    server.serve_forever()


if __name__ == "__main__":
    main()
