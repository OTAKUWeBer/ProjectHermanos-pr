
from __future__ import annotations

import argparse
import base64
import datetime
import hashlib
import http.server
import json
import logging
import os
import random
import secrets
import socket
import socketserver
import sqlite3
import struct
import subprocess
import sys
import threading
import time
import zlib
from contextlib import contextmanager
from pathlib import Path
from typing import Iterator
from urllib.parse import parse_qs, urlsplit

SERVER_DIR = Path(__file__).resolve().parent
if str(SERVER_DIR) not in sys.path:
    sys.path.insert(0, str(SERVER_DIR))

from battle import BattleServer, build_check_ingame_player_res

DEFAULT_AUTH_HOST = "0.0.0.0"
DEFAULT_AUTH_PORT = 18787
DEFAULT_GUEST_DB = SERVER_DIR / "config" / "local-guest-auth.sqlite3"
DEFAULT_PLAYERS_DB = SERVER_DIR / "config" / "players.sqlite"
DEFAULT_LOG_PATH = SERVER_DIR / "logs" / "freefire-server.log"
DEFAULT_HTTP_HOST = "0.0.0.0"
DEFAULT_HTTP_PORT = 18788
DEFAULT_TCP_HOST = "0.0.0.0"
DEFAULT_TCP_PORT = 18789
DEFAULT_BATTLE_HOST = ""
DEFAULT_BATTLE_PORT = 18790
MAX_PACKET = 2 * 1024 * 1024
DEFAULT_ACCOUNT_ID = 1_000_001
STARTING_COINS = 2_000_000_000
STARTING_GEMS = 2_000_000_000
CLIENT_PROFILE_AVATAR_IDS = (
    101000001,
    101000005,
    101000006,
    101000007,
    101000008,
    101000009,
    101000010,
    102000004,
    102000005,
    102000006,
    102000007,
    102000008,
    102000009,
    102000010,
    102000011,
)



GUEST_APP_ID = "100067"


def init_guest_db(db_path: Path) -> None:
    db_path.parent.mkdir(parents=True, exist_ok=True)
    with sqlite3.connect(str(db_path)) as db:
        db.execute(
            "CREATE TABLE IF NOT EXISTS guest_accounts ("
            "uid INTEGER PRIMARY KEY, password_sha256 TEXT NOT NULL UNIQUE, created_at INTEGER NOT NULL)"
        )


def init_players_db(db_path: Path) -> None:
    db_path.parent.mkdir(parents=True, exist_ok=True)
    with sqlite3.connect(str(db_path)) as db:
        db.execute(
            "CREATE TABLE IF NOT EXISTS players ("
            "account_id INTEGER PRIMARY KEY AUTOINCREMENT, "
            "username TEXT NOT NULL, "
            "username_lower TEXT NOT NULL UNIQUE, "
            "password_hash TEXT NOT NULL, "
            "open_id TEXT NOT NULL UNIQUE, "
            "created_at INTEGER NOT NULL, "
            "last_login_at INTEGER NOT NULL)"
        )
        db.execute(
            "CREATE TABLE IF NOT EXISTS player_sessions ("
            "token TEXT PRIMARY KEY, "
            "account_id INTEGER NOT NULL, "
            "open_id TEXT NOT NULL, "
            "expires_at INTEGER NOT NULL)"
        )
        row = db.execute("SELECT MAX(account_id) FROM players").fetchone()
        if row and row[0] is None:
            db.execute("INSERT OR IGNORE INTO sqlite_sequence(name, seq) VALUES('players', 1000000)")
            db.execute("UPDATE sqlite_sequence SET seq = 1000000 WHERE name = 'players' AND seq < 1000000")


def _hash_player_password(password: str, salt: bytes | None = None) -> str:
    salt_bytes = salt if salt is not None else secrets.token_bytes(16)
    digest = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), salt_bytes, 100_000)
    return f"{salt_bytes.hex()}:{digest.hex()}"


def _verify_player_password(password: str, stored: str) -> bool:
    try:
        salt_hex, digest_hex = stored.split(":", 1)
        expected = hashlib.pbkdf2_hmac(
            "sha256", password.encode("utf-8"), bytes.fromhex(salt_hex), 100_000
        ).hex()
        return secrets.compare_digest(expected, digest_hex)
    except (ValueError, TypeError):
        return False


def _valid_username(username: str) -> str | None:
    cleaned = username.strip()
    if len(cleaned) < 3 or len(cleaned) > 15:
        return None
    for ch in cleaned:
        if not (ch.isalnum() or ch in "_.-"):
            return None
    return cleaned


PROJECT_HERMANOS_AUTH_HTML = """<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1,maximum-scale=1,user-scalable=no">
<title>Project Hermanos</title>
<style>
*{box-sizing:border-box;margin:0;padding:0;font-family:-apple-system,BlinkMacSystemFont,'Segoe UI',Roboto,sans-serif}
html,body{height:100%;background:#070b12;color:#eef2f7;overflow:hidden}
body{display:flex;align-items:center;justify-content:center;padding:16px;background:radial-gradient(120% 100% at 15% 10%,#15243b 0%,#090e17 55%,#05070c 100%)}
.glow{position:fixed;inset:0;pointer-events:none;background:radial-gradient(circle at 85% 20%,rgba(0,229,255,.12),transparent 42%),radial-gradient(circle at 15% 85%,rgba(255,179,0,.11),transparent 45%)}
.card{position:relative;width:100%;max-width:390px;background:rgba(15,22,35,.88);backdrop-filter:blur(18px);-webkit-backdrop-filter:blur(18px);border:1px solid rgba(255,255,255,.1);border-radius:18px;padding:24px 22px 20px;box-shadow:0 24px 60px rgba(0,0,0,.65),inset 0 1px 0 rgba(255,255,255,.08)}
.brand{display:flex;align-items:center;justify-content:space-between;margin-bottom:18px}
.brand-left{display:flex;align-items:center;gap:10px}
.emblem{width:36px;height:36px;border-radius:10px;background:linear-gradient(135deg,#ffb300,#ff6d00);display:flex;align-items:center;justify-content:center;box-shadow:0 6px 18px rgba(255,145,0,.35)}
.emblem svg{width:20px;height:20px;fill:#0a0e17}
.title{font-size:18px;font-weight:800;letter-spacing:.6px;background:linear-gradient(90deg,#ffffff,#cbe7ff);-webkit-background-clip:text;-webkit-text-fill-color:transparent}
.sub{font-size:11px;color:#7f92ad;letter-spacing:1.2px;text-transform:uppercase;margin-top:1px}
.badge{font-size:10px;font-weight:700;padding:4px 8px;border-radius:999px;background:rgba(0,229,255,.12);color:#53e9ff;border:1px solid rgba(0,229,255,.28)}
.tabs{display:grid;grid-template-columns:1fr 1fr;gap:6px;background:rgba(7,11,18,.75);padding:4px;border-radius:12px;border:1px solid rgba(255,255,255,.06);margin-bottom:16px}
.tab{border:none;background:transparent;color:#8aa0bc;font-size:13px;font-weight:700;padding:9px 0;border-radius:9px;cursor:pointer;transition:all .18s ease}
.tab.active{background:linear-gradient(135deg,#ffb300,#ff8f00);color:#090d14;box-shadow:0 4px 14px rgba(255,160,0,.3)}
.field{margin-bottom:13px}
.label-row{display:flex;justify-content:space-between;align-items:center;margin-bottom:6px}
label{font-size:12px;font-weight:600;color:#b8c7dc}
.counter{font-size:11px;color:#6e829e;font-variant-numeric:tabular-nums}
.input-wrap{position:relative}
input{width:100%;height:42px;background:rgba(6,10,17,.85);border:1px solid rgba(255,255,255,.12);border-radius:10px;padding:0 13px;color:#f3f7fc;font-size:14px;outline:none;transition:border-color .18s,box-shadow .18s}
input:focus{border-color:#ffb300;box-shadow:0 0 0 3px rgba(255,179,0,.16)}
.toggle-pw{position:absolute;right:8px;top:50%;transform:translateY(-50%);border:none;background:transparent;color:#7f92ad;font-size:11px;font-weight:700;padding:6px 8px;cursor:pointer}
.btn{width:100%;height:44px;margin-top:4px;border:none;border-radius:11px;background:linear-gradient(135deg,#ffb300 0%,#ff7b00 100%);color:#0a0e16;font-size:14px;font-weight:800;letter-spacing:.5px;cursor:pointer;box-shadow:0 10px 24px rgba(255,136,0,.32);transition:transform .12s,opacity .15s}
.btn:active{transform:scale(.985)}
.btn:disabled{opacity:.6;cursor:not-allowed}
.msg{min-height:18px;margin-top:10px;font-size:12px;text-align:center;color:#ff6b7a;font-weight:600}
.msg.ok{color:#4ef0a8}
.foot{margin-top:14px;padding-top:12px;border-top:1px solid rgba(255,255,255,.07);display:flex;justify-content:space-between;align-items:center;font-size:11px;color:#6c7f99}
</style>
</head>
<body>
<div class="glow"></div>
<div class="card">
  <div class="brand">
    <div class="brand-left">
      <div class="emblem">
        <svg viewBox="0 0 24 24"><path d="M12 2L4 5v6.09c0 5.05 3.41 9.76 8 10.91 4.59-1.15 8-5.86 8-10.91V5l-8-3zm0 10.99h6c-.53 3.72-2.89 7.05-6 8.11V13H6V6.3l6-2.25v8.94z"/></svg>
      </div>
      <div>
        <div class="title">PROJECT HERMANOS</div>
        <div class="sub">Account Portal</div>
      </div>
    </div>
    <span class="badge">ASIA</span>
  </div>
  <div class="tabs">
    <button type="button" class="tab active" id="tab-login" onclick="setMode('login')">Sign In</button>
    <button type="button" class="tab" id="tab-register" onclick="setMode('register')">Create Account</button>
  </div>
  <form id="auth-form" onsubmit="return submitForm(event)">
    <div class="field">
      <div class="label-row">
        <label for="username">Username</label>
        <span class="counter" id="u-count">0/15</span>
      </div>
      <div class="input-wrap">
        <input id="username" name="username" type="text" maxlength="15" autocomplete="username" placeholder="3-15 chars (A-Z, 0-9, _.-)" required oninput="updateCount()">
      </div>
    </div>
    <div class="field">
      <div class="label-row">
        <label for="password">Password</label>
        <span class="counter">min 4 chars</span>
      </div>
      <div class="input-wrap">
        <input id="password" name="password" type="password" maxlength="64" autocomplete="current-password" placeholder="Enter password" required>
        <button type="button" class="toggle-pw" onclick="togglePw()">SHOW</button>
      </div>
    </div>
    <button type="submit" class="btn" id="submit-btn">SIGN IN</button>
    <div class="msg" id="msg"></div>
  </form>
  <div class="foot">
    <span>Saved to server profile</span>
    <span>Max 15 chars</span>
  </div>
</div>
<script>
var mode='login';
function setMode(m){
  mode=m;
  document.getElementById('tab-login').classList.toggle('active',m==='login');
  document.getElementById('tab-register').classList.toggle('active',m==='register');
  document.getElementById('submit-btn').textContent=m==='login'?'SIGN IN':'CREATE ACCOUNT';
  document.getElementById('password').setAttribute('autocomplete',m==='login'?'current-password':'new-password');
  setMsg('');
}
function updateCount(){
  var v=document.getElementById('username').value;
  document.getElementById('u-count').textContent=v.length+'/15';
}
function togglePw(){
  var el=document.getElementById('password');
  var btn=document.querySelector('.toggle-pw');
  if(el.type==='password'){el.type='text';btn.textContent='HIDE';}
  else{el.type='password';btn.textContent='SHOW';}
}
function setMsg(t,ok){
  var el=document.getElementById('msg');
  el.textContent=t||'';
  el.className=ok?'msg ok':'msg';
}
function submitForm(e){
  e.preventDefault();
  var u=document.getElementById('username').value.trim();
  var p=document.getElementById('password').value;
  if(u.length<3||u.length>15){setMsg('Username must be 3 to 15 characters.');return false;}
  if(!/^[A-Za-z0-9_.-]+$/.test(u)){setMsg('Use only letters, numbers, _, ., -');return false;}
  if(p.length<4){setMsg('Password must be at least 4 characters.');return false;}
  var btn=document.getElementById('submit-btn');
  btn.disabled=true;
  setMsg('Connecting...',true);
  fetch(mode==='login'?'/auth/api/login':'/auth/api/register',{
    method:'POST',
    headers:{'Content-Type':'application/json'},
    body:JSON.stringify({username:u,password:p})
  }).then(function(r){return r.json();}).then(function(d){
    if(d&&d.ok&&d.redirect){
      setMsg('Authenticated. Entering lobby...',true);
      window.location.href=d.redirect;
    }else{
      btn.disabled=false;
      setMsg((d&&d.message)||'Authentication failed.');
    }
  }).catch(function(){
    btn.disabled=false;
    setMsg('Server unreachable.');
  });
  return false;
}
</script>
</body>
</html>"""


class GuestAuthHandler(http.server.BaseHTTPRequestHandler):
    server_version = "FreeFireLocalGuest/0.2"

    def log_message(self, fmt: str, *args: object) -> None:
        status = str(args[1]) if len(args) > 1 else "?"
        path = urlsplit(self.path).path
        logging.info("LOCAL-AUTH %s %s %s status=%s", self.address_string(), self.command, path, status)

    def _json(self, status: int, payload: dict[str, object]) -> None:
        body = json.dumps(payload, separators=(",", ":")).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(body)

    def _html(self, status: int, html: str) -> None:
        body = html.encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "text/html; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(body)

    def _parse_post_fields(self) -> tuple[dict[str, str], dict[str, object]] | None:
        try:
            length = int(self.headers.get("Content-Length", "0"))
            if length <= 0 or length > 16_384:
                return None
            raw = self.rfile.read(length).decode("utf-8", "strict")
            ctype = (self.headers.get("Content-Type") or "").lower()
            if "application/json" in ctype:
                data = json.loads(raw)
                if not isinstance(data, dict):
                    return None
                return ({k: str(v) for k, v in data.items()}, data)
            form = parse_qs(raw, strict_parsing=True)
            fields = {key: values[-1] for key, values in form.items() if values}
            return (fields, dict(fields))
        except (ValueError, UnicodeDecodeError, json.JSONDecodeError):
            return None

    def do_POST(self) -> None:
        parsed = self._parse_post_fields()
        path = urlsplit(self.path).path
        if parsed is None:
            logging.warning("LOCAL-AUTH rejected POST %s reason=malformed-form", path)
            self._json(400, {"error": "error_params"})
            return
        fields, _ = parsed
        if path == "/oauth/guest/register":
            self._register(fields)
        elif path == "/oauth/guest/token/grant":
            self._grant(fields)
        elif path == "/auth/api/login":
            self._player_login(fields)
        elif path == "/auth/api/register":
            self._player_register(fields)
        elif path == "/oauth/token/facebook/exchange":
            self._fb_exchange(fields)
        elif path == "/oauth/token/inspect":
            self._token_inspect(fields)
        elif path == "/oauth/logout":
            self._logout(fields)
        elif path == "/oauth/user/info/get":
            self._user_info(fields)
        else:
            self._json(404, {"error": "error_params"})

    def do_GET(self) -> None:
        parsed_url = urlsplit(self.path)
        path = parsed_url.path
        query = {k: v[-1] for k, v in parse_qs(parsed_url.query).items() if v}
        if path in {"/v2.5/dialog/oauth", "/dialog/oauth", "/auth/login"}:
            self._html(200, PROJECT_HERMANOS_AUTH_HTML)
        elif path == "/oauth/token/inspect":
            self._token_inspect(query)
        elif path == "/oauth/user/info/get":
            self._user_info(query)
        elif path.startswith("/v2.5/") and path[6:].isdigit():
            self._json(200, {"id": path[6:], "supports_implicit_sdk_logging": False})
        elif path == "/pay/options/get":
            self._json(200, {"channels": [], "items": [], "rebates": []})
        elif path == "/pay/rebate/options/get":
            self._json(200, {"rebates": []})
        elif path == "/app/point/get_balance":
            self._json(200, {"result": 0, "balance": 0})
        else:
            self._json(404, {"error": "error_params"})

    def _issue_player_session(self, db: sqlite3.Connection, account_id: int, open_id: str) -> tuple[str, int]:
        token = secrets.token_urlsafe(32)
        expires_at = int(time.time()) + 86_400 * 30
        db.execute(
            "INSERT INTO player_sessions(token, account_id, open_id, expires_at) VALUES(?,?,?,?)",
            (token, account_id, open_id, expires_at),
        )
        return token, expires_at

    def _build_fb_redirect(self, token: str, account_id: int) -> str:
        payload = json.dumps({"user_id": str(account_id)}, separators=(",", ":")).encode("utf-8")
        sr_payload = base64.urlsafe_b64encode(payload).decode("ascii").rstrip("=")
        return f"fbconnect://success#access_token={token}&expires_in=86400&signed_request=ph.{sr_payload}"

    def _player_register(self, fields: dict[str, str]) -> None:
        username = _valid_username(fields.get("username", ""))
        password = fields.get("password", "")
        if not username:
            self._json(200, {"ok": False, "message": "Username must be 3-15 chars (A-Z, 0-9, _.-)."})
            return
        if len(password) < 4:
            self._json(200, {"ok": False, "message": "Password must be at least 4 characters."})
            return
        now = int(time.time())
        pw_hash = _hash_player_password(password)
        with sqlite3.connect(str(self.server.players_db_path)) as db:
            existing = db.execute(
                "SELECT account_id FROM players WHERE username_lower = ?",
                (username.lower(),),
            ).fetchone()
            if existing:
                self._json(200, {"ok": False, "message": "Username already exists."})
                return
            cur = db.execute(
                "INSERT INTO players(username, username_lower, password_hash, open_id, created_at, last_login_at) "
                "VALUES(?,?,?,?,?,?)",
                (username, username.lower(), pw_hash, f"pending-{secrets.token_hex(8)}", now, now),
            )
            account_id = int(cur.lastrowid)
            open_id = f"ph-{account_id}"
            db.execute("UPDATE players SET open_id = ? WHERE account_id = ?", (open_id, account_id))
            token, _ = self._issue_player_session(db, account_id, open_id)
        logging.info("PLAYER-AUTH register account_id=%d username=%s", account_id, username)
        self._json(
            200,
            {
                "ok": True,
                "account_id": account_id,
                "username": username,
                "redirect": self._build_fb_redirect(token, account_id),
            },
        )

    def _player_login(self, fields: dict[str, str]) -> None:
        username = fields.get("username", "").strip()
        password = fields.get("password", "")
        if not username or len(username) > 15 or not password:
            self._json(200, {"ok": False, "message": "Invalid username or password."})
            return
        now = int(time.time())
        with sqlite3.connect(str(self.server.players_db_path)) as db:
            row = db.execute(
                "SELECT account_id, username, password_hash, open_id FROM players WHERE username_lower = ?",
                (username.lower(),),
            ).fetchone()
            if not row or not _verify_player_password(password, str(row[2])):
                self._json(200, {"ok": False, "message": "Wrong username or password."})
                return
            account_id = int(row[0])
            canonical_name = str(row[1])
            open_id = str(row[3])
            db.execute("UPDATE players SET last_login_at = ? WHERE account_id = ?", (now, account_id))
            token, _ = self._issue_player_session(db, account_id, open_id)
        logging.info("PLAYER-AUTH login account_id=%d username=%s", account_id, canonical_name)
        self._json(
            200,
            {
                "ok": True,
                "account_id": account_id,
                "username": canonical_name,
                "redirect": self._build_fb_redirect(token, account_id),
            },
        )

    def _fb_exchange(self, fields: dict[str, str]) -> None:
        fb_token = fields.get("facebook_access_token", "") or fields.get("access_token", "")
        now = int(time.time())
        with sqlite3.connect(str(self.server.players_db_path)) as db:
            row = db.execute(
                "SELECT account_id, open_id, expires_at FROM player_sessions WHERE token = ? AND expires_at > ?",
                (fb_token, now),
            ).fetchone()
            if not row:
                self._json(200, {"error": "error_token"})
                return
            account_id, open_id, expires_at = int(row[0]), str(row[1]), int(row[2])
        logging.info("PLAYER-AUTH fb_exchange account_id=%d open_id=%s", account_id, open_id)
        self._json(
            200,
            {
                "open_id": open_id,
                "access_token": fb_token,
                "refresh_token": fb_token,
                "expiry_time": expires_at,
                "platform": 0,
            },
        )

    def _token_inspect(self, fields: dict[str, str]) -> None:
        token = fields.get("token", "") or fields.get("access_token", "")
        now = int(time.time())
        with sqlite3.connect(str(self.server.players_db_path)) as db:
            row = db.execute(
                "SELECT account_id, open_id, expires_at FROM player_sessions WHERE token = ? AND expires_at > ?",
                (token, now),
            ).fetchone()
            if not row:
                self._json(200, {"error": "invalid_grant"})
                return
            _, open_id, expires_at = int(row[0]), str(row[1]), int(row[2])
        self._json(
            200,
            {
                "open_id": open_id,
                "access_token": token,
                "expiry_time": expires_at,
                "platform": 0,
            },
        )

    def _logout(self, fields: dict[str, str]) -> None:
        token = fields.get("access_token", "") or fields.get("token", "")
        if token:
            with sqlite3.connect(str(self.server.players_db_path)) as db:
                db.execute("DELETE FROM player_sessions WHERE token = ?", (token,))
        self._json(200, {"result": 0})

    def _user_info(self, fields: dict[str, str]) -> None:
        token = fields.get("access_token", "")
        open_id = fields.get("open_id", "")
        with sqlite3.connect(str(self.server.players_db_path)) as db:
            row = None
            if token:
                row = db.execute(
                    "SELECT p.open_id, p.username FROM player_sessions s JOIN players p ON p.account_id = s.account_id WHERE s.token = ?",
                    (token,),
                ).fetchone()
            elif open_id:
                row = db.execute(
                    "SELECT open_id, username FROM players WHERE open_id = ?",
                    (open_id,),
                ).fetchone()
        if not row:
            self._json(200, {"error": "error_token"})
            return
        self._json(200, {"open_id": str(row[0]), "nickname": str(row[1]), "gender": 1, "icon": ""})

    def _register(self, fields: dict[str, str]) -> None:
        password = fields.get("password", "")
        if not password or fields.get("app_id") != GUEST_APP_ID:
            logging.warning(
                "LOCAL-AUTH guest register rejected password_present=%s app_id_match=%s",
                bool(password),
                fields.get("app_id") == GUEST_APP_ID,
            )
            self._json(200, {"error": "error_params"})
            return
        password_hash = hashlib.sha256(password.encode("utf-8")).hexdigest()
        with sqlite3.connect(str(self.server.db_path)) as db:
            row = db.execute(
                "SELECT uid FROM guest_accounts WHERE password_sha256 = ?", (password_hash,)
            ).fetchone()
            if row:
                uid = int(row[0])
                reused = True
            else:
                uid = secrets.randbelow(8_000_000_000_000_000) + 1_000_000_000_000_000
                db.execute(
                    "INSERT INTO guest_accounts(uid,password_sha256,created_at) VALUES(?,?,?)",
                    (uid, password_hash, int(time.time())),
                )
                reused = False
        logging.info("LOCAL-AUTH guest register success uid=%d reused=%s", uid, reused)
        self._json(200, {"uid": uid})

    def _grant(self, fields: dict[str, str]) -> None:
        try:
            uid = int(fields.get("uid", ""))
        except ValueError:
            uid = 0
        password = fields.get("password", "")
        password_hash = hashlib.sha256(password.encode("utf-8")).hexdigest()
        with sqlite3.connect(str(self.server.db_path)) as db:
            row = db.execute(
                "SELECT 1 FROM guest_accounts WHERE uid = ? AND password_sha256 = ?",
                (uid, password_hash),
            ).fetchone()
        if not row:
            logging.warning("LOCAL-AUTH guest token rejected reason=unknown-credentials uid=%d", uid)
            self._json(200, {"error": "error_token"})
            return
        if fields.get("response_type") != "token":
            logging.warning("LOCAL-AUTH guest token rejected reason=response-type uid=%d", uid)
            self._json(200, {"error": "error_token"})
            return
        logging.info("LOCAL-AUTH guest token granted uid=%d", uid)
        self._json(
            200,
            {
                "open_id": f"local-{uid}",
                "access_token": secrets.token_urlsafe(32),
                "refresh_token": secrets.token_urlsafe(32),
                "expiry_time": int(time.time()) + 86_400,
            },
        )


class GuestHTTPServer(http.server.ThreadingHTTPServer):
    allow_reuse_address = True
    daemon_threads = True


def make_guest_server(
    host: str,
    port: int,
    db_path: Path,
    players_db_path: Path = DEFAULT_PLAYERS_DB,
) -> GuestHTTPServer:
    init_guest_db(db_path)
    init_players_db(players_db_path)
    server = GuestHTTPServer((host, port), GuestAuthHandler)
    server.db_path = db_path
    server.players_db_path = players_db_path
    return server


def _varint(value: int) -> bytes:
    if value < 0:
        value &= (1 << 64) - 1
    out = bytearray()
    while value > 0x7F:
        out.append((value & 0x7F) | 0x80)
        value >>= 7
    out.append(value)
    return bytes(out)


def _field_varint(tag: int, value: int) -> bytes:
    return _varint((tag << 3) | 0) + _varint(value)


def _field_bytes(tag: int, value: str | bytes) -> bytes:
    raw = value.encode("utf-8") if isinstance(value, str) else value
    return _varint((tag << 3) | 2) + _varint(len(raw)) + raw


def _field_double(tag: int, value: float) -> bytes:
    return _varint((tag << 3) | 1) + struct.pack("<d", float(value))


_CASUAL_TIPS = "TXT_CASUAL_MODE_ENTRY_SOLO_DESC"
OPENING_ROW_CATALOG = [
    (2, 1, 1, "TXT_LADDER_MATCH", "TXT_LADDER_MATCH", "1;2;4"),
    (1, 1, 1, "TXT_ROOM_MAP_PARADISE", "", "1;2;4"),
    (1, 3, 1, "TXT_ROOM_MAP_AZORES", "", "1;2;4"),
    (1, 3, 3, "TXT_OB8_XJL_FATEROYALE_NAME", _CASUAL_TIPS, "1;2"),
    (1, 1, 7, "T_12_C_MODE_ZOMBIEPANICGROUND_NAME", _CASUAL_TIPS, "1;2;4"),
    (1, 1, 4, "TXT_MODE_ZOMBIEPANIC_NAME", _CASUAL_TIPS, "1;2;4"),
]
DEFAULT_LOBBY_SHOW_WEAPON_ID = 907000010
_OPENING_LOGGED = False
GAME_MODE_NAMES = {
    1: "Battle Royale",
    2: "Speed Royale",
    3: "Fate Royale",
    4: "Death Race / Zombie",
    7: "Zombie Uprising",
}


def _opening_rows() -> list[tuple[int, int, int, str, str, str]]:
    raw = os.environ.get("FF_OPENING_ROWS", "").strip()
    if not raw:
        return list(OPENING_ROW_CATALOG)
    by_key = {(r[0], r[1], r[2]): r for r in OPENING_ROW_CATALOG}
    rows = []
    for item in raw.split(";"):
        try:
            mm, mid, gm = (int(x) for x in item.strip().split(":"))
        except ValueError:
            logging.warning("FF_OPENING_ROWS: ignoring bad entry %r", item)
            continue
        rows.append(by_key.get((mm, mid, gm), (mm, mid, gm, "TXT_MODE_NAME", _CASUAL_TIPS, "1;2;4")))
    return rows or list(OPENING_ROW_CATALOG)


def _env_str(name: str, default: str) -> str:
    return os.environ.get(name, default)


def build_game_opening_info_res(request_content: bytes = b"") -> bytes:
    language, region = "en", ""
    try:
        req = parse_proto_fields(request_content) if request_content else {}
        if 2 in req and isinstance(req[2][-1], bytes) and req[2][-1]:
            language = req[2][-1].decode("utf-8", "replace")
        if 1 in req and isinstance(req[1][-1], bytes):
            region = req[1][-1].decode("utf-8", "replace")
    except (ValueError, IndexError):
        pass
    logging.info("GAMEOPENINGINFO request region=%r language=%r", region, language)

    profile = os.environ.get("FF_OPENING_PROFILE", "full").strip().lower()
    start_wd, end_wd = 0, 6
    start_time = _env_str("FF_START_TIME", "00:00:00")
    end_time = _env_str("FF_END_TIME", "23:59:59")
    cfg_start = _env_str("FF_CONFIG_START", "2019-01-01 00:00:00")
    cfg_end = _env_str("FF_CONFIG_END", "2099-12-31 23:59:59")
    if profile == "empty":
        start_wd, end_wd, start_time, end_time, cfg_start, cfg_end = 0, 0, "", "", "", ""
    elif profile == "iso7":
        start_wd, end_wd = 1, 7
    elif profile != "full":
        logging.warning("FF_OPENING_PROFILE=%r unknown; using 'full'", profile)
        profile = "full"

    rows = _opening_rows()
    global _OPENING_LOGGED
    if not _OPENING_LOGGED:
        _OPENING_LOGGED = True
        logging.info(
            "GAMEOPENINGINFO profile=%s weekdays=%d..%d daily=%r..%r config=%r..%r language=%r rows=%d",
            profile, start_wd, end_wd, start_time, end_time, cfg_start, cfg_end, language, len(rows),
        )
    opening_rows = []
    for match_mode, map_id, game_mode, name_key, tips_key, players in rows:
        opening_rows.append(
            b"".join(
                [
                    _field_varint(1, map_id),
                    _field_bytes(3, name_key),
                    _field_bytes(4, language),
                    _field_varint(5, start_wd),
                    _field_bytes(6, start_time),
                    _field_varint(7, end_wd),
                    _field_bytes(8, end_time),
                    _field_bytes(9, tips_key),
                    _field_varint(10, 0),
                    _field_varint(11, 0),
                    _field_varint(12, 1),
                    _field_varint(13, game_mode),
                    _field_varint(14, match_mode),
                    _field_varint(15, 0),
                    _field_bytes(17, cfg_start),
                    _field_bytes(18, cfg_end),
                    _field_bytes(19, players),
                    _field_varint(20, 2 if map_id == 1 else 0),
                ]
            )
        )

    desc_list_body = b"".join(_field_bytes(1, row) for row in opening_rows)
    desc_list_msg  = desc_list_body

    used_modes = sorted({r[2] for r in rows})
    mode_name_descs = b"".join(
        _field_bytes(
            1,
            b"".join(
                [
                    _field_varint(1, gm),
                    _field_bytes(2, language),
                    _field_bytes(3, GAME_MODE_NAMES.get(gm, f"Mode {gm}")),
                ]
            ),
        )
        for gm in used_modes
    )
    mode_name_list_msg = mode_name_descs

    return b"".join(
        [
            _field_bytes(1, desc_list_msg),
            _field_varint(2, 0),
            _field_bytes(3, mode_name_list_msg),
        ]
    )


def build_tcp_message_notify(
    account_id: int, protocol: int, command: int, content: bytes, ret: int = 0
) -> bytes:
    return b"".join(
        [
            _field_varint(1, account_id),
            _field_varint(2, protocol),
            _field_varint(3, ret),
            _field_varint(4, command),
            _field_bytes(5, content),
        ]
    )


def parse_proto_fields(buf: bytes) -> dict[int, list[int | bytes]]:
    fields: dict[int, list[int | bytes]] = {}
    pos = 0
    while pos < len(buf):
        key, pos = _read_varint(buf, pos)
        tag, wire = key >> 3, key & 7
        if tag == 0:
            raise ValueError("invalid protobuf tag 0")
        if wire == 0:
            value, pos = _read_varint(buf, pos)
        elif wire == 1:
            if pos + 8 > len(buf):
                raise ValueError("truncated fixed64 field")
            value = buf[pos : pos + 8]
            pos += 8
        elif wire == 2:
            size, pos = _read_varint(buf, pos)
            if size > len(buf) - pos:
                raise ValueError("truncated length-delimited field")
            value = buf[pos : pos + size]
            pos += size
        elif wire == 5:
            if pos + 4 > len(buf):
                raise ValueError("truncated fixed32 field")
            value = buf[pos : pos + 4]
            pos += 4
        else:
            raise ValueError(f"unsupported protobuf wire type {wire}")
        fields.setdefault(tag, []).append(value)
    return fields


def _packed_uints(fields: dict[int, list[int | bytes]], tag: int) -> list[int]:
    values: list[int] = []
    for value in fields.get(tag, []):
        if isinstance(value, int):
            values.append(value)
            continue
        if not isinstance(value, bytes):
            continue
        pos = 0
        while pos < len(value):
            item, pos = _read_varint(value, pos)
            values.append(item)
    return values


def _scalar(fields: dict[int, list[int | bytes]], tag: int, default: int = 0) -> int:
    value = fields.get(tag, [default])[-1]
    return int(value) if isinstance(value, int) else default


def _str_field(fields: dict[int, list[int | bytes]], tag: int, default: str = "") -> str:
    value = fields.get(tag, [None])[-1]
    return value.decode("utf-8", "replace") if isinstance(value, bytes) else default


def _pack_uints(tag: int, values: list[int]) -> bytes:
    if not values:
        return b""
    return _field_bytes(tag, b"".join(_varint(int(v)) for v in values))


LEVEL_EXP_THRESHOLDS = [
    0, 100, 300, 600, 1000, 1500, 2100, 2800, 3600, 4500,
    5500, 6700, 8100, 9700, 11500, 13500, 15700, 18100, 20700, 23500,
    26500, 29700, 33100, 36700, 40500, 44500, 48700, 53100, 57700, 62500,
]


def _level_for_exp(exp: int) -> int:
    lvl = 1
    for i, threshold in enumerate(LEVEL_EXP_THRESHOLDS, 1):
        if exp >= threshold:
            lvl = i
        else:
            break
    if exp > LEVEL_EXP_THRESHOLDS[-1]:
        lvl = len(LEVEL_EXP_THRESHOLDS) + (exp - LEVEL_EXP_THRESHOLDS[-1]) // 5000
    return max(1, lvl)


def _encode_item(item: dict[str, int]) -> bytes:
    item_id = item.get("id", item.get("item_id", 0))
    return b"".join(
        [
            _field_varint(1, item_id),
            _field_varint(2, item["cnt"]),
            _field_varint(3, item.get("expire_time", 0)),
            _field_varint(4, item.get("left_use_times", 0)),
            _field_varint(5, item.get("history_owned_cnt", 0)),
            _field_varint(6, item.get("left_expire_time", 0)),
            _field_varint(7, item.get("item_status", 1)),
            _field_varint(8, item.get("item_type", 0)),
            _field_varint(9, item.get("item_sub_type", 0)),
        ]
    )


class LocalStore:

    def __init__(self, db_path: Path, catalog_path: Path, item_catalog_path: Path, *, unlock_all_items: bool = True):
        self.db_path = db_path
        self.catalog_path = catalog_path
        self.item_catalog_path = item_catalog_path
        self.unlock_all_items = unlock_all_items
        self.lock = threading.RLock()
        self._groups: dict[int, dict[str, object]] = {}
        self._groups_by_id: dict[int, dict[str, object]] = {}
        self._pending_invites: dict[int, int] = {}
        self._next_group_id = 10001
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        self.catalog_path.parent.mkdir(parents=True, exist_ok=True)
        if not self.catalog_path.exists():
            self.catalog_path.write_text(
                json.dumps(
                    {
                        "comment": "Use only item IDs present in this client build's bundled item definitions.",
                        "items": [],
                    },
                    indent=2,
                )
                + "\n",
                encoding="utf-8",
            )
        self.catalog = self._read_catalog()
        self.item_catalog = self._read_item_catalog()
        with self._connect() as db:
            db.execute(
                """CREATE TABLE IF NOT EXISTS wallet (
                    account_id INTEGER PRIMARY KEY,
                    coins INTEGER NOT NULL,
                    gems INTEGER NOT NULL,
                    gop_gems INTEGER NOT NULL DEFAULT 0,
                    total_topup INTEGER NOT NULL DEFAULT 0
                )"""
            )
            db.execute(
                """CREATE TABLE IF NOT EXISTS inventory (
                    account_id INTEGER NOT NULL,
                    item_id INTEGER NOT NULL,
                    cnt INTEGER NOT NULL,
                    expire_time INTEGER NOT NULL DEFAULT 0,
                    left_use_times INTEGER NOT NULL DEFAULT 0,
                    history_owned_cnt INTEGER NOT NULL DEFAULT 0,
                    left_expire_time INTEGER NOT NULL DEFAULT 0,
                    item_status INTEGER NOT NULL DEFAULT 1,
                    item_type INTEGER NOT NULL DEFAULT 0,
                    item_sub_type INTEGER NOT NULL DEFAULT 0,
                    PRIMARY KEY (account_id, item_id)
                )"""
            )
            db.execute(
                """CREATE TABLE IF NOT EXISTS purchases (
                    account_id INTEGER NOT NULL,
                    store_id INTEGER NOT NULL,
                    purchase_count INTEGER NOT NULL DEFAULT 0,
                    PRIMARY KEY (account_id, store_id)
                )"""
            )
            db.execute(
                """CREATE TABLE IF NOT EXISTS lottery_draws (
                    draw_id INTEGER PRIMARY KEY AUTOINCREMENT,
                    account_id INTEGER NOT NULL,
                    chest_id INTEGER NOT NULL,
                    draw_count INTEGER NOT NULL,
                    cost_gems INTEGER NOT NULL,
                    reward_ids_json TEXT NOT NULL,
                    created_at INTEGER NOT NULL
                )"""
            )
            db.execute(
                """CREATE TABLE IF NOT EXISTS inventory_seeded (
                    account_id INTEGER PRIMARY KEY
                )"""
            )
            db.execute(
                """CREATE TABLE IF NOT EXISTS selected_items_state (
                    account_id INTEGER PRIMARY KEY,
                    avatar_id INTEGER NOT NULL DEFAULT 101000001,
                    skin_color INTEGER NOT NULL DEFAULT 0,
                    clothes_json TEXT NOT NULL DEFAULT '[]',
                    banner_id INTEGER NOT NULL DEFAULT 0,
                    head_pic INTEGER NOT NULL DEFAULT 0,
                    slots_json TEXT NOT NULL DEFAULT '[]',
                    loadouts_json TEXT NOT NULL DEFAULT '[]',
                    emotes_json TEXT NOT NULL DEFAULT '[]',
                    shows_json TEXT NOT NULL DEFAULT '[]'
                )"""
            )
            db.execute(
                """CREATE TABLE IF NOT EXISTS avatar_outfits (
                    account_id INTEGER NOT NULL,
                    avatar_id INTEGER NOT NULL,
                    skin_color INTEGER NOT NULL DEFAULT 0,
                    clothes_json TEXT NOT NULL DEFAULT '[]',
                    PRIMARY KEY(account_id, avatar_id)
                )"""
            )
            db.execute(
                """INSERT OR IGNORE INTO avatar_outfits(account_id,avatar_id,skin_color,clothes_json)
                   SELECT account_id,avatar_id,skin_color,clothes_json FROM selected_items_state"""
            )
            db.execute(
                """CREATE TABLE IF NOT EXISTS local_account_profile (
                    account_id INTEGER PRIMARY KEY,
                    nickname TEXT NOT NULL
                )"""
            )
            db.execute(
                """CREATE TABLE IF NOT EXISTS account_progress (
                    account_id INTEGER PRIMARY KEY,
                    level INTEGER NOT NULL DEFAULT 1,
                    exp INTEGER NOT NULL DEFAULT 0,
                    clan_id INTEGER NOT NULL DEFAULT 0,
                    rank INTEGER NOT NULL DEFAULT 1,
                    max_rank INTEGER NOT NULL DEFAULT 1,
                    ranking_points INTEGER NOT NULL DEFAULT 1000,
                    need_last_season INTEGER NOT NULL DEFAULT 0
                )"""
            )
            try:
                db.execute(
                    "ALTER TABLE account_progress ADD COLUMN need_last_season INTEGER NOT NULL DEFAULT 0"
                )
            except sqlite3.OperationalError:
                pass
            db.execute("UPDATE account_progress SET need_last_season = 0 WHERE need_last_season != 0")
            db.execute(
                """CREATE TABLE IF NOT EXISTS avatar_skills (
                    account_id INTEGER NOT NULL,
                    avatar_id INTEGER NOT NULL,
                    slot_id INTEGER NOT NULL,
                    skill_id INTEGER NOT NULL DEFAULT 0,
                    PRIMARY KEY(account_id, avatar_id, slot_id)
                )"""
            )
            db.execute(
                """CREATE TABLE IF NOT EXISTS mails_seeded (
                    account_id INTEGER PRIMARY KEY
                )"""
            )
            db.execute(
                """CREATE TABLE IF NOT EXISTS mails (
                    account_id INTEGER NOT NULL,
                    mail_id INTEGER NOT NULL,
                    type INTEGER NOT NULL DEFAULT 0,
                    title TEXT NOT NULL,
                    content TEXT NOT NULL,
                    receive_time INTEGER NOT NULL,
                    status INTEGER NOT NULL DEFAULT 0,
                    source INTEGER NOT NULL DEFAULT 1,
                    action_type INTEGER NOT NULL DEFAULT 0,
                    awards_json TEXT NOT NULL DEFAULT '{}',
                    PRIMARY KEY(account_id, mail_id)
                )"""
            )
            db.execute(
                """CREATE TABLE IF NOT EXISTS broadcast_state (
                    account_id INTEGER PRIMARY KEY,
                    broadcast_switch INTEGER NOT NULL DEFAULT 1,
                    closed_chests_json TEXT NOT NULL DEFAULT '[]'
                )"""
            )
            db.execute(
                """CREATE TABLE IF NOT EXISTS activity_progress (
                    account_id INTEGER NOT NULL,
                    activity_id INTEGER NOT NULL,
                    progress INTEGER NOT NULL DEFAULT 1,
                    state INTEGER NOT NULL DEFAULT 1,
                    PRIMARY KEY(account_id, activity_id)
                )"""
            )
            db.execute(
                """CREATE TABLE IF NOT EXISTS clans (
                    clan_id INTEGER PRIMARY KEY AUTOINCREMENT,
                    clan_name TEXT NOT NULL UNIQUE,
                    captain_id INTEGER NOT NULL,
                    create_at INTEGER NOT NULL,
                    clan_level INTEGER NOT NULL DEFAULT 1,
                    capacity INTEGER NOT NULL DEFAULT 20,
                    entry_level INTEGER NOT NULL DEFAULT 1,
                    entry_type INTEGER NOT NULL DEFAULT 2,
                    clan_logo INTEGER NOT NULL DEFAULT 1,
                    announcement TEXT NOT NULL DEFAULT '',
                    slogan TEXT NOT NULL DEFAULT '',
                    region TEXT NOT NULL DEFAULT 'BD',
                    honor_point INTEGER NOT NULL DEFAULT 1000,
                    race_point INTEGER NOT NULL DEFAULT 500,
                    extended_times INTEGER NOT NULL DEFAULT 0,
                    claimed_race_stage INTEGER NOT NULL DEFAULT 0
                )"""
            )
            db.execute(
                """CREATE TABLE IF NOT EXISTS clan_members (
                    clan_id INTEGER NOT NULL,
                    account_id INTEGER NOT NULL,
                    member_type INTEGER NOT NULL DEFAULT 1,
                    join_at INTEGER NOT NULL,
                    honor_point INTEGER NOT NULL DEFAULT 0,
                    race_point INTEGER NOT NULL DEFAULT 0,
                    last_gain_rp_at INTEGER NOT NULL DEFAULT 0,
                    signin_mask INTEGER NOT NULL DEFAULT 0,
                    signin_claimed_mask INTEGER NOT NULL DEFAULT 0,
                    PRIMARY KEY(clan_id, account_id)
                )"""
            )
            db.execute(
                """CREATE TABLE IF NOT EXISTS clan_applicants (
                    clan_id INTEGER NOT NULL,
                    applicant_id INTEGER NOT NULL,
                    create_at INTEGER NOT NULL,
                    PRIMARY KEY(clan_id, applicant_id)
                )"""
            )
            db.execute(
                """CREATE TABLE IF NOT EXISTS match_history (
                    history_id INTEGER PRIMARY KEY AUTOINCREMENT,
                    account_id INTEGER NOT NULL,
                    match_id INTEGER NOT NULL,
                    rank INTEGER NOT NULL,
                    player_count INTEGER NOT NULL,
                    kills INTEGER NOT NULL,
                    damage INTEGER NOT NULL,
                    survival_time INTEGER NOT NULL,
                    map_id INTEGER NOT NULL,
                    game_mode INTEGER NOT NULL,
                    match_mode INTEGER NOT NULL,
                    group_mode INTEGER NOT NULL,
                    created_at INTEGER NOT NULL,
                    headshots INTEGER NOT NULL DEFAULT 0,
                    headshot_kills INTEGER NOT NULL DEFAULT 0,
                    knockdowns INTEGER NOT NULL DEFAULT 0,
                    moving_distance INTEGER NOT NULL DEFAULT 0,
                    coins_gain INTEGER NOT NULL DEFAULT 0,
                    exp_gain INTEGER NOT NULL DEFAULT 0,
                    rp_before INTEGER NOT NULL DEFAULT 1000,
                    rp_after INTEGER NOT NULL DEFAULT 1000,
                    rp_delta INTEGER NOT NULL DEFAULT 0,
                    rank_before INTEGER NOT NULL DEFAULT 1,
                    rank_after INTEGER NOT NULL DEFAULT 1,
                    level_before INTEGER NOT NULL DEFAULT 1,
                    level_after INTEGER NOT NULL DEFAULT 1,
                    exp_before INTEGER NOT NULL DEFAULT 0,
                    exp_after INTEGER NOT NULL DEFAULT 0,
                    avatar_id INTEGER NOT NULL DEFAULT 101000001,
                    banner_id INTEGER NOT NULL DEFAULT 901000001,
                    head_pic INTEGER NOT NULL DEFAULT 902000001
                )"""
            )
            existing_prog = {r[1] for r in db.execute("PRAGMA table_info(account_progress)")}
            for col_name, col_def in (
                ("rank", "INTEGER NOT NULL DEFAULT 1"),
                ("max_rank", "INTEGER NOT NULL DEFAULT 1"),
                ("ranking_points", "INTEGER NOT NULL DEFAULT 1000"),
            ):
                if col_name not in existing_prog:
                    db.execute(f"ALTER TABLE account_progress ADD COLUMN {col_name} {col_def}")
            existing_hist = {r[1] for r in db.execute("PRAGMA table_info(match_history)")}
            for col_name, col_def in (
                ("headshots", "INTEGER NOT NULL DEFAULT 0"),
                ("headshot_kills", "INTEGER NOT NULL DEFAULT 0"),
                ("knockdowns", "INTEGER NOT NULL DEFAULT 0"),
                ("moving_distance", "INTEGER NOT NULL DEFAULT 0"),
                ("coins_gain", "INTEGER NOT NULL DEFAULT 0"),
                ("exp_gain", "INTEGER NOT NULL DEFAULT 0"),
                ("rp_before", "INTEGER NOT NULL DEFAULT 1000"),
                ("rp_after", "INTEGER NOT NULL DEFAULT 1000"),
                ("rp_delta", "INTEGER NOT NULL DEFAULT 0"),
                ("rank_before", "INTEGER NOT NULL DEFAULT 1"),
                ("rank_after", "INTEGER NOT NULL DEFAULT 1"),
                ("level_before", "INTEGER NOT NULL DEFAULT 1"),
                ("level_after", "INTEGER NOT NULL DEFAULT 1"),
                ("exp_before", "INTEGER NOT NULL DEFAULT 0"),
                ("exp_after", "INTEGER NOT NULL DEFAULT 0"),
                ("avatar_id", "INTEGER NOT NULL DEFAULT 101000001"),
                ("banner_id", "INTEGER NOT NULL DEFAULT 901000001"),
                ("head_pic", "INTEGER NOT NULL DEFAULT 902000001"),
            ):
                if col_name not in existing_hist:
                    db.execute(f"ALTER TABLE match_history ADD COLUMN {col_name} {col_def}")
            existing_sel = {r[1] for r in db.execute("PRAGMA table_info(selected_items_state)")}
            if "loadouts_json" not in existing_sel:
                db.execute("ALTER TABLE selected_items_state ADD COLUMN loadouts_json TEXT NOT NULL DEFAULT '[]'")
            db.execute(
                """CREATE TABLE IF NOT EXISTS friends (
                    account_id INTEGER NOT NULL,
                    friend_id INTEGER NOT NULL,
                    created_at INTEGER NOT NULL,
                    PRIMARY KEY (account_id, friend_id)
                )"""
            )
            db.execute(
                """CREATE TABLE IF NOT EXISTS friend_requests (
                    adder INTEGER NOT NULL,
                    addee INTEGER NOT NULL,
                    created_at INTEGER NOT NULL,
                    PRIMARY KEY (adder, addee)
                )"""
            )
            self._seed_default_clans(db)

    @contextmanager
    def _connect(self) -> Iterator[sqlite3.Connection]:
        db = sqlite3.connect(self.db_path, timeout=10)
        db.row_factory = sqlite3.Row
        try:
            yield db
            db.commit()
        except Exception:
            db.rollback()
            raise
        finally:
            db.close()

    def _read_catalog(self) -> list[dict[str, object]]:
        data = json.loads(self.catalog_path.read_text(encoding="utf-8"))
        items = data.get("items", [])
        if not isinstance(items, list):
            raise ValueError("catalog 'items' must be an array")
        clean: list[dict[str, object]] = []
        seen: set[int] = set()
        for raw in items:
            if not isinstance(raw, dict):
                raise ValueError("each catalog item must be an object")
            item = dict(raw)
            for key in ("store_id", "item_id", "coins_price", "gems_price"):
                if not isinstance(item.get(key), int) or item[key] < 0:
                    raise ValueError(f"catalog item requires non-negative integer {key}")
            if item["store_id"] in seen:
                raise ValueError(f"duplicate store_id {item['store_id']}")
            seen.add(int(item["store_id"]))
            item.setdefault("sort_id", int(item["store_id"]))
            item.setdefault("name", "")
            item.setdefault("desc", "")
            item.setdefault("coins_price", 0)
            item.setdefault("gems_price", 0)
            item.setdefault("tag_type", 0)
            item.setdefault("tag_value", 0)
            item.setdefault("limited_purchase_times", 0)
            item.setdefault("type_override", 0)
            item.setdefault("item_count", 1)
            item.setdefault("item_type", 0)
            item.setdefault("item_sub_type", 0)
            clean.append(item)
        return clean

    def _read_item_catalog(self) -> list[dict[str, int]]:
        data = json.loads(self.item_catalog_path.read_text(encoding="utf-8"))
        items = data.get("items", [])
        if not isinstance(items, list):
            raise ValueError("item catalog 'items' must be an array")
        clean: list[dict[str, int]] = []
        seen: set[int] = set()
        for raw in items:
            if not isinstance(raw, dict):
                raise ValueError("each item definition must be an object")
            item_id = raw.get("item_id")
            item_type = raw.get("item_type")
            subtype = raw.get("item_sub_type", 0)
            if not all(isinstance(value, int) and value >= 0 for value in (item_id, item_type, subtype)):
                raise ValueError("item definitions require non-negative integer item_id, item_type, and item_sub_type")
            if item_id in seen:
                raise ValueError(f"duplicate item_id {item_id}")
            seen.add(item_id)
            clean.append({"item_id": item_id, "item_type": item_type, "item_sub_type": subtype})
        return clean

    def _ensure_account(self, db: sqlite3.Connection, account_id: int) -> sqlite3.Row:
        default_avatar = next(
            (item["item_id"] for item in self.item_catalog if item["item_type"] == 1),
            101000001,
        )
        db.execute(
            "INSERT OR IGNORE INTO wallet(account_id, coins, gems) VALUES (?, ?, ?)",
            (account_id, STARTING_COINS, STARTING_GEMS),
        )
        db.execute(
            """INSERT OR IGNORE INTO selected_items_state(account_id, avatar_id, shows_json)
               VALUES (?, ?, ?)""",
            (account_id, default_avatar, json.dumps([DEFAULT_LOBBY_SHOW_WEAPON_ID])),
        )
        if self.unlock_all_items:
            seeded = db.execute(
                "INSERT OR IGNORE INTO inventory_seeded(account_id) VALUES (?)", (account_id,)
            ).rowcount
            if seeded:
                db.executemany(
                    """INSERT OR IGNORE INTO inventory(account_id,item_id,cnt,item_type,item_sub_type)
                       VALUES(?,?,1,?,?)""",
                    [
                        (account_id, item["item_id"], item["item_type"], item["item_sub_type"])
                        for item in self.item_catalog
                    ],
                )
        db.execute(
            """INSERT OR IGNORE INTO account_progress(
                   account_id, level, exp, clan_id, rank, max_rank, ranking_points
               ) VALUES (?, 1, 0, 0, 1, 1, ?)""",
            (account_id, RANK_STARTING_POINTS),
        )
        db.execute(
            """INSERT OR IGNORE INTO broadcast_state(account_id, broadcast_switch, closed_chests_json)
               VALUES (?, 1, '[]')""",
            (account_id,),
        )
        mail_seeded = db.execute(
            "INSERT OR IGNORE INTO mails_seeded(account_id) VALUES (?)",
            (account_id,),
        ).rowcount
        if mail_seeded:
            now_ts = int(time.time())
            db.executemany(
                """INSERT OR IGNORE INTO mails(
                       account_id, mail_id, type, title, content, receive_time, status, source, action_type, awards_json
                   ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
                [
                    (
                        account_id,
                        1001,
                        0,
                        "10,000 EXP Level-Up Pack",
                        "Claim your 10,000 EXP reward to level up instantly along with Gold and Diamonds!",
                        now_ts,
                        0,
                        1,
                        0,
                        json.dumps({"items": [{"item_id": 1102000002, "cnt": 1, "item_type": 11}, {"item_id": 1102000001, "cnt": 1, "item_type": 11}], "coins": 5000, "gems": 100, "exps": 10000}),
                    ),
                    (
                        account_id,
                        1002,
                        0,
                        "Local Server Welcome Gift",
                        "Welcome to Free Fire 1.25.3 Local Server. Enjoy Luck Royale, Guilds, Events, and Squad Mode!",
                        now_ts - 60,
                        0,
                        1,
                        0,
                        json.dumps({"items": [{"item_id": 802000001, "cnt": 5, "item_type": 8}], "coins": 10000, "gems": 200, "exps": 0}),
                    ),
                ],
            )
        has_pack3 = db.execute(
            "SELECT 1 FROM mails WHERE account_id=? AND mail_id=1003",
            (account_id,),
        ).fetchone()
        if has_pack3 is None:
            now_ts = int(time.time())
            db.execute(
                """INSERT OR IGNORE INTO mails(
                       account_id, mail_id, type, title, content, receive_time, status, source, action_type, awards_json
                   ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
                (
                    account_id,
                    1003,
                    0,
                    "10,000 EXP & Luck Royale Starter Pack",
                    "Contains 100% & 50% EXP Cards, Diamond & Gold Royale Vouchers, 10,000 Coins, 500 Diamonds, and 10,000 EXP (relog updates HUD level).",
                    now_ts,
                    0,
                    1,
                    0,
                    json.dumps(
                        {
                            "items": [
                                {"item_id": 1102000002, "cnt": 2, "item_type": 11},
                                {"item_id": 1102000001, "cnt": 2, "item_type": 11},
                                {"item_id": 802000001, "cnt": 10, "item_type": 8},
                                {"item_id": 802000000, "cnt": 10, "item_type": 8},
                            ],
                            "coins": 10000,
                            "gems": 500,
                            "exps": 10000,
                        }
                    ),
                ),
            )
        return db.execute("SELECT * FROM wallet WHERE account_id=?", (account_id,)).fetchone()

    def nickname_for(self, account_id: int, fallback: str) -> str:
        with self.lock, self._connect() as db:
            self._ensure_account(db, account_id)
            db.execute(
                "INSERT OR IGNORE INTO local_account_profile(account_id,nickname) VALUES(?,?)",
                (account_id, fallback),
            )
            row = db.execute(
                "SELECT nickname FROM local_account_profile WHERE account_id=?", (account_id,)
            ).fetchone()
        return str(row["nickname"])

    def set_nickname(self, account_id: int, nickname: str) -> str:
        clean = " ".join(nickname.split())[:24]
        if not clean:
            raise ValueError("nickname cannot be empty")
        with self.lock, self._connect() as db:
            self._ensure_account(db, account_id)
            db.execute(
                """INSERT INTO local_account_profile(account_id,nickname) VALUES(?,?)
                   ON CONFLICT(account_id) DO UPDATE SET nickname=excluded.nickname""",
                (account_id, clean),
            )
        return clean

    def profile_state(self, account_id: int) -> dict[str, object]:
        with self.lock, self._connect() as db:
            self._ensure_account(db, account_id)
            row = db.execute(
                "SELECT * FROM selected_items_state WHERE account_id=?", (account_id,)
            ).fetchone()
            outfit = db.execute(
                "SELECT skin_color,clothes_json FROM avatar_outfits WHERE account_id=? AND avatar_id=?",
                (account_id, int(row["avatar_id"])),
            ).fetchone()
        outfit = outfit or row
        return {
            "avatar_id": int(row["avatar_id"]),
            "skin_color": int(outfit["skin_color"]),
            "clothes": [int(value) for value in json.loads(outfit["clothes_json"])],
            "banner_id": int(row["banner_id"]),
            "head_pic": int(row["head_pic"]),
        }

    def profile_avatar_ids(self) -> tuple[int, ...]:
        catalog_ids = {
            int(item["item_id"])
            for item in self.item_catalog
            if int(item.get("item_type", 0)) == 1
        }
        return tuple(
            avatar_id
            for avatar_id in CLIENT_PROFILE_AVATAR_IDS
            if avatar_id in catalog_ids
        )

    def unlock_avatar(self, account_id: int, avatar_id: int) -> bool:
        item = next(
            (item for item in self.item_catalog
             if int(item.get("item_type", 0)) == 1
             and int(item["item_id"]) == int(avatar_id)),
            None,
        )
        if item is None:
            return False
        with self.lock, self._connect() as db:
            self._ensure_account(db, account_id)
            db.execute(
                """INSERT INTO inventory(account_id,item_id,cnt,item_type,item_sub_type,item_status)
                   VALUES(?,?,1,1,?,1)
                   ON CONFLICT(account_id,item_id) DO UPDATE SET
                   cnt=MAX(inventory.cnt,1), item_type=1,
                   item_sub_type=excluded.item_sub_type, item_status=1""",
                (account_id, int(avatar_id), int(item.get("item_sub_type", 0))),
            )
        return True

    def set_profile(
        self,
        account_id: int,
        *,
        avatar_id: int | None = None,
        clothes: list[int] | None = None,
        skin_color: int | None = None,
    ) -> dict[str, object]:
        with self.lock, self._connect() as db:
            self._ensure_account(db, account_id)
            current = db.execute(
                "SELECT avatar_id,skin_color,clothes_json FROM selected_items_state WHERE account_id=?",
                (account_id,),
            ).fetchone()
            target_avatar = int(avatar_id if avatar_id is not None else current["avatar_id"])
            updates: dict[str, object] = {}
            if avatar_id is not None:
                updates["avatar_id"] = target_avatar
                if target_avatar != int(current["avatar_id"]):
                    target_outfit = db.execute(
                        "SELECT skin_color,clothes_json FROM avatar_outfits WHERE account_id=? AND avatar_id=?",
                        (account_id, target_avatar),
                    ).fetchone()
                    updates["skin_color"] = int(target_outfit["skin_color"]) if target_outfit else 0
                    updates["clothes_json"] = str(target_outfit["clothes_json"]) if target_outfit else "[]"
            if clothes is not None:
                updates["clothes_json"] = json.dumps([int(value) for value in clothes])
            if skin_color is not None:
                updates["skin_color"] = int(skin_color)
            if updates:
                assignments = ", ".join(f"{key}=?" for key in updates)
                db.execute(
                    f"UPDATE selected_items_state SET {assignments} WHERE account_id=?",
                    (*updates.values(), account_id),
                )
            selected = db.execute(
                "SELECT skin_color,clothes_json FROM selected_items_state WHERE account_id=?",
                (account_id,),
            ).fetchone()
            db.execute(
                """INSERT INTO avatar_outfits(account_id,avatar_id,skin_color,clothes_json)
                   VALUES(?,?,?,?)
                   ON CONFLICT(account_id,avatar_id) DO UPDATE SET
                   skin_color=excluded.skin_color,clothes_json=excluded.clothes_json""",
                (account_id, target_avatar, int(selected["skin_color"]), str(selected["clothes_json"])),
            )
        return self.profile_state(account_id)

    def wallet_values(self, account_id: int) -> tuple[int, int]:
        with self.lock, self._connect() as db:
            wallet = self._ensure_account(db, account_id)
            return int(wallet["coins"]), int(wallet["gems"])

    def wallet_response(self, account_id: int) -> bytes:
        with self.lock, self._connect() as db:
            wallet = self._ensure_account(db, account_id)
            encoded_wallet = b"".join(
                [
                    _field_varint(1, wallet["coins"]),
                    _field_varint(2, wallet["gems"]),
                    _field_varint(3, wallet["gop_gems"]),
                    _field_varint(4, wallet["total_topup"]),
                ]
            )
        return _field_varint(1, account_id) + _field_bytes(2, encoded_wallet)

    def items_response(self, account_id: int) -> bytes:
        with self.lock, self._connect() as db:
            self._ensure_account(db, account_id)
            rows = db.execute(
                "SELECT * FROM inventory WHERE account_id=? ORDER BY item_id", (account_id,)
            ).fetchall()
        return b"".join(_field_bytes(1, _encode_item(dict(row))) for row in rows)

    def backpack_response(self, account_id: int) -> bytes:
        with self.lock, self._connect() as db:
            wallet = self._ensure_account(db, account_id)
            rows = db.execute(
                "SELECT * FROM inventory WHERE account_id=? ORDER BY item_id", (account_id,)
            ).fetchall()
        wallet_message = b"".join(
            [
                _field_varint(1, wallet["coins"]),
                _field_varint(2, wallet["gems"]),
                _field_varint(3, wallet["gop_gems"]),
                _field_varint(4, wallet["total_topup"]),
            ]
        )
        selected_items = self.selected_items_message(account_id)
        items = b"".join(_field_bytes(3, _encode_item(dict(row))) for row in rows)

        return _field_bytes(1, wallet_message) + _field_bytes(2, selected_items) + items

    def selected_items_message(self, account_id: int) -> bytes:
        with self.lock, self._connect() as db:
            self._ensure_account(db, account_id)
            row = db.execute(
                "SELECT * FROM selected_items_state WHERE account_id=?", (account_id,)
            ).fetchone()
            outfit = db.execute(
                "SELECT skin_color,clothes_json FROM avatar_outfits WHERE account_id=? AND avatar_id=?",
                (account_id, int(row["avatar_id"])),
            ).fetchone()
        slots = [int(value) for value in json.loads(row["slots_json"])]
        loadouts = [int(value) for value in json.loads(row["loadouts_json"])]
        outfit = outfit or row
        clothes = [int(value) for value in json.loads(outfit["clothes_json"])]
        skin_color = int(outfit["skin_color"])
        shows = [int(value) for value in json.loads(row["shows_json"])] or [DEFAULT_LOBBY_SHOW_WEAPON_ID]
        emotes = json.loads(row["emotes_json"])
        logging.info(
            "Serving selected items account=%d avatar=%d clothes=%s loadouts=%s emotes=%s",
            account_id,
            int(row["avatar_id"]),
            clothes,
            loadouts,
            [(int(item["slot_id"]), int(item["emote_id"])) for item in emotes],
        )
        selected = bytearray()
        selected.extend(_field_varint(1, int(row["avatar_id"])))
        selected.extend(_field_varint(2, skin_color))
        for value in clothes:
            selected.extend(_field_varint(3, value))
        for lid in loadouts:
            selected.extend(
                _field_bytes(
                    4,
                    _field_varint(1, lid)
                    + _field_varint(2, 99)
                    + _field_varint(3, 1),
                )
            )
        selected.extend(_field_varint(5, int(row["banner_id"])))
        selected.extend(_field_varint(6, int(row["head_pic"])))
        for value in slots:
            selected.extend(_field_varint(7, value))
        encoded_emotes = bytearray()
        for item in emotes:
            encoded_emotes.extend(
                _field_bytes(
                    1,
                    _field_varint(1, int(item["slot_id"]))
                    + _field_varint(2, int(item["emote_id"])),
                )
            )


        selected.extend(_field_bytes(8, bytes(encoded_emotes)))
        for value in shows:
            selected.extend(_field_varint(9, value))
        return bytes(selected)

    def selected_items_response(
        self,
        account_id: int,
        *,
        avatar_id: int | None = None,
        clothes: list[int] | None = None,
        skin_color: int | None = None,
        slots: list[int] | None = None,
        loadouts: list[int] | None = None,
        emote: tuple[int, int] | None = None,
        head_pic: int | None = None,
        banner_id: int | None = None,
        shows: list[int] | None = None,
    ) -> bytes:
        with self.lock, self._connect() as db:
            self._ensure_account(db, account_id)
            row = db.execute(
                "SELECT * FROM selected_items_state WHERE account_id=?", (account_id,)
            ).fetchone()
            updates: dict[str, object] = {}
            if avatar_id is not None:
                updates["avatar_id"] = avatar_id
            if clothes is not None:
                updates["clothes_json"] = json.dumps(clothes)
            if skin_color is not None:
                updates["skin_color"] = skin_color
            if slots is not None:
                updates["slots_json"] = json.dumps(slots)
            if loadouts is not None:
                updates["loadouts_json"] = json.dumps(loadouts)
            if shows is not None:
                updates["shows_json"] = json.dumps(shows)
            if head_pic is not None:
                updates["head_pic"] = head_pic
            if banner_id is not None:
                updates["banner_id"] = banner_id
            if emote is not None:
                emotes = json.loads(row["emotes_json"])
                slot_id, emote_id = emote
                emotes = [item for item in emotes if int(item["slot_id"]) != slot_id]
                if emote_id:
                    emotes.append({"slot_id": slot_id, "emote_id": emote_id})
                updates["emotes_json"] = json.dumps(sorted(emotes, key=lambda item: int(item["slot_id"])))
            if updates:
                assignments = ", ".join(f"{key}=?" for key in updates)
                db.execute(
                    f"UPDATE selected_items_state SET {assignments} WHERE account_id=?",
                    (*updates.values(), account_id),
                )
        return _field_bytes(1, self.selected_items_message(account_id))

    def store_response(self, account_id: int) -> bytes:
        with self.lock, self._connect() as db:
            self._ensure_account(db, account_id)
            counts = {
                row["store_id"]: row["purchase_count"]
                for row in db.execute(
                    "SELECT store_id, purchase_count FROM purchases WHERE account_id=?",
                    (account_id,),
                )
            }
        now = str(int(time.time()))
        result = bytearray()
        for item in self.catalog:
            store_id = int(item["store_id"])
            store_item = b"".join(
                [
                    _field_varint(1, store_id),
                    _field_varint(2, int(item["sort_id"])),
                    _field_varint(3, int(item["item_id"])),
                    _field_bytes(4, now),
                    _field_bytes(5, ""),
                    _field_bytes(6, str(item["name"])),
                    _field_bytes(7, str(item["desc"])),
                    _field_varint(8, int(item["coins_price"])),
                    _field_varint(9, int(item["gems_price"])),
                    _field_varint(10, int(item["tag_type"])),
                    _field_varint(11, int(item["tag_value"])),
                    _field_varint(12, int(item["limited_purchase_times"])),
                    _field_varint(13, int(counts.get(store_id, 0))),
                    _field_varint(14, 1 if item.get("is_new", False) else 0),
                    _field_varint(15, int(item["type_override"])),
                    _field_varint(16, 1 if item.get("is_original_type_remain", False) else 0),
                    _field_varint(17, 1 if item.get("is_recommended", False) else 0),
                    _field_bytes(18, str(item.get("image_url", ""))),
                    _field_bytes(19, str(item.get("language", ""))),
                    _field_varint(20, 1 if item.get("is_vfx", False) else 0),
                    _field_bytes(21, str(item.get("real_image_url", ""))),
                ]
            )
            result.extend(_field_bytes(1, store_item))
        return bytes(result)

    def purchase_response(self, account_id: int, request: bytes) -> tuple[bytes, str]:
        fields = parse_proto_fields(request)
        known_store_ids = {int(row["store_id"]) for row in self.catalog}
        looks_like_proto_request = (
            7 in fields
            or any(
                isinstance(value, bytes)
                for tag in (2, 3)
                for value in fields.get(tag, [])
            )
            or (
                _scalar(fields, 1) not in known_store_ids
                and _scalar(fields, 4) in known_store_ids
            )
        )
        if looks_like_proto_request:
            store_id = _scalar(fields, 4)
            trans_id = _scalar(fields, 5)
            requested_count = max(1, min(99, _scalar(fields, 6, 1)))
            currency_type = _scalar(fields, 7)
            client_price = _scalar(fields, 8, 0)
        else:
            store_id = _scalar(fields, 1)
            trans_id = _scalar(fields, 2)
            requested_count = max(1, min(99, _scalar(fields, 3, 1)))
            currency_type = _scalar(fields, 4)
            client_price = _scalar(fields, 5, 0)
        logging.info(
            "Purchase request store_id=%d count=%d currency_type=%d client_price=%d",
            store_id,
            requested_count,
            currency_type,
            client_price,
        )
        entry = next((row for row in self.catalog if int(row["store_id"]) == store_id), None)
        if entry is None:
            return b"", f"purchase rejected: unknown store_id={store_id}"
        limit = int(entry["limited_purchase_times"])
        cost_per_item = int(entry["coins_price"] if currency_type == 1 else entry["gems_price"] if currency_type == 2 else 0)
        if currency_type not in (1, 2) or cost_per_item <= 0:
            return b"", f"purchase rejected: unsupported currency/store_id={store_id}"
        cost = cost_per_item * requested_count
        granted = int(entry["item_count"]) * requested_count
        item_id = int(entry["item_id"])
        with self.lock, self._connect() as db:
            db.execute("BEGIN IMMEDIATE")
            wallet = self._ensure_account(db, account_id)
            count_row = db.execute(
                "SELECT purchase_count FROM purchases WHERE account_id=? AND store_id=?",
                (account_id, store_id),
            ).fetchone()
            already_bought = int(count_row[0]) if count_row else 0
            if limit and already_bought + requested_count > limit:
                db.rollback()
                return b"", f"purchase rejected: purchase limit reached store_id={store_id}"
            balance_column = "coins" if currency_type == 1 else "gems"
            balance = int(wallet[balance_column])
            if balance < cost:
                db.rollback()
                return b"", f"purchase rejected: insufficient funds store_id={store_id}"
            db.execute(
                f"UPDATE wallet SET {balance_column}={balance_column}-? WHERE account_id=?",
                (cost, account_id),
            )
            db.execute(
                """INSERT INTO inventory(account_id,item_id,cnt,item_type,item_sub_type)
                   VALUES(?,?,?,?,?)
                   ON CONFLICT(account_id,item_id) DO UPDATE SET cnt=cnt+excluded.cnt""",
                (
                    account_id,
                    item_id,
                    granted,
                    int(entry["item_type"]),
                    int(entry["item_sub_type"]),
                ),
            )
            db.execute(
                """INSERT INTO purchases(account_id,store_id,purchase_count) VALUES(?,?,?)
                   ON CONFLICT(account_id,store_id) DO UPDATE SET purchase_count=purchase_count+excluded.purchase_count""",
                (account_id, store_id, requested_count),
            )
            updated = db.execute("SELECT * FROM wallet WHERE account_id=?", (account_id,)).fetchone()
            db.commit()
        item = {
            "id": item_id,
            "cnt": granted,
            "item_type": int(entry["item_type"]),
            "item_sub_type": int(entry["item_sub_type"]),
        }
        change = b"".join(
            [
                _field_varint(1, trans_id),
                _field_bytes(2, _encode_item(item)),
                _field_varint(4, -cost if currency_type == 1 else 0),
                _field_varint(5, -cost if currency_type == 2 else 0),
                _field_varint(7, 2),
                _field_varint(9, updated["gop_gems"]),
                _field_varint(10, updated["total_topup"]),
            ]
        )
        response = b"".join(
            [
                _field_bytes(1, change),
                _field_varint(2, updated["coins"]),
                _field_varint(3, updated["gems"]),
            ]
        )
        return response, f"purchase accepted store_id={store_id} count={requested_count}"

    def _seed_default_clans(self, db: sqlite3.Connection) -> None:
        count = int(db.execute("SELECT COUNT(*) FROM clans").fetchone()[0])
        if count > 0:
            return
        now = int(time.time())
        seeds = [
            ("Alpha Squad", 2_000_001, 3, 25, 4500, 1200, "Join us for Ranked and Squad matches!", "Booyah Every Match", 2, 1),
            ("Booyah Legends", 2_000_002, 2, 20, 2800, 800, "Active daily players welcome.", "Play Hard Win Easy", 2, 2),
            ("Shadow Hunters", 2_000_003, 1, 20, 1200, 400, "Casual and Rush Hour guild.", "Strike From Shadows", 2, 3),
        ]
        for name, cap_id, lvl, cap, honor, rp, ann, slogan, etype, logo in seeds:
            cur = db.execute(
                """INSERT INTO clans(
                       clan_name, captain_id, create_at, clan_level, capacity, entry_level,
                       entry_type, clan_logo, announcement, slogan, region, honor_point, race_point
                   ) VALUES (?, ?, ?, ?, ?, 1, ?, ?, ?, ?, 'BD', ?, ?)""",
                (name, cap_id, now - 86400 * 7, lvl, cap, etype, logo, ann, slogan, honor, rp),
            )
            cid = int(cur.lastrowid)
            db.execute(
                """INSERT OR IGNORE INTO local_account_profile(account_id, nickname) VALUES (?, ?)""",
                (cap_id, f"{name.split()[0]}Leader"),
            )
            db.execute(
                """INSERT OR IGNORE INTO account_progress(account_id, level, exp, clan_id) VALUES (?, ?, ?, ?)""",
                (cap_id, 20 + lvl * 5, 25000, cid),
            )
            db.execute(
                """INSERT OR IGNORE INTO clan_members(clan_id, account_id, member_type, join_at, honor_point, race_point, last_gain_rp_at)
                   VALUES (?, ?, 3, ?, ?, ?, ?)""",
                (cid, cap_id, now - 86400 * 7, honor, rp, now),
            )

    def clan_basic_data(self, account_id: int, region: str, fallback_nick: str = "LocalPlayer") -> tuple[bytes, bytes]:
        with self.lock, self._connect() as db:
            self._ensure_account(db, account_id)
            prog = db.execute(
                "SELECT clan_id FROM account_progress WHERE account_id=?",
                (account_id,),
            ).fetchone()
            cid = int(prog["clan_id"]) if prog else 0
            if cid <= 0:
                return b"", b""
            crow = db.execute("SELECT * FROM clans WHERE clan_id=?", (cid,)).fetchone()
            if crow is None:
                return b"", b""
            member_num = int(
                db.execute("SELECT COUNT(*) FROM clan_members WHERE clan_id=?", (cid,)).fetchone()[0]
            )
            captain_id = int(crow["captain_id"])
            cap_basic = self._clan_member_basic(db, captain_id, fallback_nick, region)
            clan_basic = b"".join(
                [
                    _field_varint(1, cid),
                    _field_bytes(2, str(crow["clan_name"])),
                    _field_varint(3, captain_id),
                    _field_varint(4, int(crow["clan_level"])),
                    _field_varint(5, int(crow["capacity"])),
                    _field_varint(6, max(1, member_num)),
                    _field_varint(7, int(crow["honor_point"])),
                ]
            )
            return clan_basic, cap_basic

    def account_progress(self, account_id: int) -> dict[str, object]:
        with self.lock, self._connect() as db:
            self._ensure_account(db, account_id)
            row = db.execute(
                """SELECT p.level, p.exp, p.clan_id, p.rank, p.max_rank, p.ranking_points,
                          COALESCE(p.need_last_season, 0) AS need_last_season,
                          COALESCE(c.clan_name, '') AS clan_name
                   FROM account_progress p
                   LEFT JOIN clans c ON c.clan_id = p.clan_id
                   WHERE p.account_id=?""",
                (account_id,),
            ).fetchone()
        return {
            "level": int(row["level"]),
            "exp": int(row["exp"]),
            "clan_id": int(row["clan_id"]),
            "clan_name": str(row["clan_name"]),
            "rank": int(row["rank"]),
            "max_rank": int(row["max_rank"]),
            "ranking_points": int(row["ranking_points"]),
            "need_last_season": int(row["need_last_season"]),
        }

    def reset_need_last_season_info(self, account_id: int) -> None:
        with self.lock, self._connect() as db:
            self._ensure_account(db, account_id)
            db.execute(
                "UPDATE account_progress SET need_last_season = 0 WHERE account_id=?",
                (account_id,),
            )

    def ranking_season_stats(self, account_id: int, season_id: int) -> dict[str, int]:
        prog = self.account_progress(account_id)
        with self.lock, self._connect() as db:
            self._ensure_account(db, account_id)
            agg = db.execute(
                """SELECT COUNT(*) AS games,
                          SUM(CASE WHEN rank = 1 THEN 1 ELSE 0 END) AS wins,
                          SUM(CASE WHEN rank <= MAX(1, player_count / 10) THEN 1 ELSE 0 END) AS top10,
                          SUM(CASE WHEN rank <= MAX(1, player_count / 2) THEN 1 ELSE 0 END) AS top50,
                          COALESCE(SUM(survival_time), 0) AS surv,
                          COALESCE(SUM(kills), 0) AS kills,
                          COALESCE(SUM(damage), 0) AS dmg,
                          COALESCE(MAX(kills), 0) AS most_kills,
                          COALESCE(MAX(damage), 0) AS most_dmg
                   FROM match_history WHERE account_id=? AND match_mode=2""",
                (account_id,),
            ).fetchone()
        return {
            "season_id": int(season_id or RANK_SEASON_ID),
            "games_played": int(agg["games"] or 0),
            "max_rank": int(prog["max_rank"]),
            "max_ranking_points": int(prog["ranking_points"]),
            "wins": int(agg["wins"] or 0),
            "top_10_percent_times": int(agg["top10"] or 0),
            "top_50_percent_times": int(agg["top50"] or 0),
            "survival_time": int(agg["surv"] or 0),
            "moving_distance": 0,
            "kills": int(agg["kills"] or 0),
            "damage": int(agg["dmg"] or 0),
            "one_game_most_kills": int(agg["most_kills"] or 0),
            "one_game_most_damage": int(agg["most_dmg"] or 0),
            "head_shot_kills": 0,
            "revivals": 0,
        }

    def rank_state(self, account_id: int) -> dict[str, int]:
        prog = self.account_progress(account_id)
        return current_rank_state(
            db_rank=int(prog["rank"]),
            db_max_rank=int(prog["max_rank"]),
            db_points=int(prog["ranking_points"]),
        )

    def skill_ids(self) -> list[int]:
        return [
            int(item["item_id"])
            for item in self.item_catalog
            if int(item.get("item_type", 0)) == 8
        ]

    def avatar_skills_map(self, account_id: int) -> dict[int, list[tuple[int, int]]]:
        with self.lock, self._connect() as db:
            self._ensure_account(db, account_id)
            rows = db.execute(
                """SELECT avatar_id, slot_id, skill_id
                   FROM avatar_skills
                   WHERE account_id=?
                   ORDER BY avatar_id, slot_id""",
                (account_id,),
            ).fetchall()
        out: dict[int, list[tuple[int, int]]] = {}
        for row in rows:
            out.setdefault(int(row["avatar_id"]), []).append(
                (int(row["slot_id"]), int(row["skill_id"]))
            )
        return out

    def unlock_skill_slot(self, account_id: int, avatar_id: int, slot_id: int) -> list[tuple[int, int]]:
        with self.lock, self._connect() as db:
            self._ensure_account(db, account_id)
            db.execute(
                """INSERT INTO avatar_skills(account_id, avatar_id, slot_id, skill_id)
                   VALUES (?, ?, ?, 0)
                   ON CONFLICT(account_id, avatar_id, slot_id) DO NOTHING""",
                (account_id, int(avatar_id), int(slot_id)),
            )
            rows = db.execute(
                """SELECT slot_id, skill_id FROM avatar_skills
                   WHERE account_id=? AND avatar_id=? ORDER BY slot_id""",
                (account_id, int(avatar_id)),
            ).fetchall()
        return [(int(r["slot_id"]), int(r["skill_id"])) for r in rows]

    def equip_skill(
        self, account_id: int, avatar_id: int, slot_id: int, skill_id: int
    ) -> list[tuple[int, int]]:
        with self.lock, self._connect() as db:
            self._ensure_account(db, account_id)
            db.execute(
                """INSERT INTO avatar_skills(account_id, avatar_id, slot_id, skill_id)
                   VALUES (?, ?, ?, ?)
                   ON CONFLICT(account_id, avatar_id, slot_id) DO UPDATE SET
                   skill_id=excluded.skill_id""",
                (account_id, int(avatar_id), int(slot_id), int(skill_id)),
            )
            rows = db.execute(
                """SELECT slot_id, skill_id FROM avatar_skills
                   WHERE account_id=? AND avatar_id=? ORDER BY slot_id""",
                (account_id, int(avatar_id)),
            ).fetchall()
        return [(int(r["slot_id"]), int(r["skill_id"])) for r in rows]

    def player_stats_response(self, account_id: int, match_mode: int = 0) -> bytes:
        with self.lock, self._connect() as db:
            self._ensure_account(db, account_id)
            if match_mode in (1, 2):
                rows = db.execute(
                    "SELECT * FROM match_history WHERE account_id=? AND match_mode=?",
                    (account_id, int(match_mode)),
                ).fetchall()
            else:
                rows = db.execute(
                    "SELECT * FROM match_history WHERE account_id=?",
                    (account_id,),
                ).fetchall()

        buckets: dict[int, list[sqlite3.Row]] = {1: [], 2: [], 4: []}
        for row in rows:
            gm = int(row["group_mode"])
            key = 2 if gm == 2 else (4 if gm == 4 else 1)
            buckets[key].append(row)

        def _encode_bucket(top_n: int, group_rows: list[sqlite3.Row]) -> bytes:
            games = len(group_rows)
            wins = sum(1 for r in group_rows if int(r["rank"]) == 1)
            kills = sum(int(r["kills"]) for r in group_rows)
            deaths = sum(0 if int(r["rank"]) == 1 else 1 for r in group_rows)
            detail = {
                "deaths": deaths,
                "top10_times": sum(1 for r in group_rows if int(r["rank"]) <= 10),
                "top_n_times": sum(1 for r in group_rows if int(r["rank"]) <= top_n),
                "distance_travelled": sum(int(r["moving_distance"]) for r in group_rows),
                "survival_time": sum(int(r["survival_time"]) for r in group_rows),
                "revives": 0,
                "highest_kills": max((int(r["kills"]) for r in group_rows), default=0),
                "damage": sum(int(r["damage"]) for r in group_rows),
                "road_kills": 0,
                "headshots": sum(int(r["headshots"]) for r in group_rows),
                "headshot_kills": sum(int(r["headshot_kills"]) for r in group_rows),
                "knock_down": sum(int(r["knockdowns"]) for r in group_rows),
                "pick_ups": games * 5,
            }
            return b"".join(
                [
                    _field_varint(1, account_id),
                    _field_varint(2, games),
                    _field_varint(3, wins),
                    _field_varint(4, kills),
                    _field_bytes(5, json.dumps(detail, separators=(",", ":"))),
                ]
            )

        return b"".join(
            [
                _field_bytes(1, _encode_bucket(10, buckets[1])),
                _field_bytes(2, _encode_bucket(5, buckets[2])),
                _field_bytes(3, _encode_bucket(3, buckets[4])),
            ]
        )

    def match_history_response(self, account_id: int, limit: int = 20) -> bytes:
        import battle

        with self.lock, self._connect() as db:
            self._ensure_account(db, account_id)
            nick_row = db.execute(
                "SELECT nickname FROM local_account_profile WHERE account_id=?",
                (account_id,),
            ).fetchone()
            prog = db.execute(
                """SELECT COALESCE(c.clan_name, '') AS clan_name
                   FROM account_progress p
                   LEFT JOIN clans c ON c.clan_id = p.clan_id
                   WHERE p.account_id=?""",
                (account_id,),
            ).fetchone()
            rows = db.execute(
                """SELECT * FROM match_history
                   WHERE account_id=?
                   ORDER BY history_id DESC
                   LIMIT ?""",
                (account_id, max(1, int(limit))),
            ).fetchall()

        nickname = str(nick_row["nickname"]) if nick_row else "LocalPlayer"
        clan_name = str(prog["clan_name"]) if prog else ""
        items: list[bytes] = []
        for r in rows:
            surv = int(r["survival_time"])
            end_time = int(r["created_at"])
            create_time = max(0, end_time - surv)
            full_res = battle.build_match_stats_res(
                account_id=account_id,
                match_id=int(r["match_id"]),
                rank=int(r["rank"]),
                player_count=int(r["player_count"]),
                kills=int(r["kills"]),
                damage=int(r["damage"]),
                survival_time=surv,
                headshots=int(r["headshots"]),
                headshot_kills=int(r["headshot_kills"]),
                knockdowns=int(r["knockdowns"]),
                moving_distance=int(r["moving_distance"]),
                map_id=int(r["map_id"]),
                game_mode=int(r["game_mode"]),
                match_mode=int(r["match_mode"]),
                group_mode=int(r["group_mode"]),
                avatar_id=int(r["avatar_id"]),
                banner_id=int(r["banner_id"]),
                head_pic=int(r["head_pic"]),
                clothes=[],
                clan_name=clan_name,
                nickname=nickname,
                level_before=int(r["level_before"]),
                level_after=int(r["level_after"]),
                exp_before=int(r["exp_before"]),
                exp_after=int(r["exp_after"]),
                exp_gain=int(r["exp_gain"]),
                coins_before=0,
                coins_after=int(r["coins_gain"]),
                coins_gain=int(r["coins_gain"]),
                rank_before=int(r["rank_before"]),
                rank_after=int(r["rank_after"]),
                rp_before=int(r["rp_before"]),
                rp_after=int(r["rp_after"]),
                rp_delta=int(r["rp_delta"]),
            )
            parsed = parse_proto_fields(full_res)
            income_raw = parsed.get(7, [b""])[-1]
            stats_raw = parsed.get(8, [b""])[-1]
            income_bytes = income_raw if isinstance(income_raw, bytes) else b""
            stats_bytes = stats_raw if isinstance(stats_raw, bytes) else b""
            entry = b"".join(
                [
                    _field_varint(1, int(r["match_id"])),
                    _field_varint(2, account_id),
                    _field_varint(3, create_time),
                    _field_varint(4, end_time),
                    _field_bytes(5, income_bytes),
                    _field_bytes(6, stats_bytes),
                ]
            )
            items.append(_field_bytes(1, entry))
        return b"".join(items)

    def add_exp(self, account_id: int, exp_delta: int) -> dict[str, int]:
        with self.lock, self._connect() as db:
            self._ensure_account(db, account_id)
            if exp_delta > 0:
                row = db.execute(
                    "SELECT exp FROM account_progress WHERE account_id=?", (account_id,)
                ).fetchone()
                new_exp = int(row["exp"]) + int(exp_delta)
                new_level = _level_for_exp(new_exp)
                db.execute(
                    "UPDATE account_progress SET exp=?, level=? WHERE account_id=?",
                    (new_exp, new_level, account_id),
                )
            else:
                row = db.execute(
                    "SELECT level, exp FROM account_progress WHERE account_id=?", (account_id,)
                ).fetchone()
                new_level, new_exp = int(row["level"]), int(row["exp"])
        return {"level": new_level, "exp": new_exp}

    def get_group(self, account_id: int) -> dict[str, object] | None:
        with self.lock:
            grp = self._groups.get(account_id)
            return dict(grp) if grp is not None else None

    def _snapshot_group(self, grp: dict[str, object]) -> dict[str, object]:
        snap = dict(grp)
        snap["members"] = {int(k): dict(v) for k, v in dict(grp.get("members", {})).items()}
        snap["map_ids"] = list(grp.get("map_ids", [1]))
        return snap


    def get_group_by_id(self, group_id: int) -> dict[str, object] | None:
        with self.lock:
            grp = self._groups_by_id.get(int(group_id))
            return self._snapshot_group(grp) if grp is not None else None

    def create_group(
        self,
        account_id: int,
        region: str,
        *,
        is_ranking_match: bool = False,
        map_ids: list[int] | None = None,
        game_mode: int = 1,
        group_mode: int = 1,
    ) -> dict[str, object]:
        with self.lock:
            aid = int(account_id)
            old = self._groups.get(aid)
            if old is not None:
                self.leave_group(aid)
            gid = aid
            now = int(time.time())
            grp: dict[str, object] = {
                "group_id": gid,
                "leader_id": aid,
                "region": region,
                "auto_group": False,
                "group_mode": int(group_mode),
                "is_ranking_match": bool(is_ranking_match),
                "map_ids": list(map_ids or [1]),
                "game_mode": int(game_mode or 1),
                "join_time": now,
                "ready": False,
                "members": {
                    aid: {"role": 1, "ready": False, "join_time": now},
                },
            }
            self._groups[aid] = grp
            self._groups_by_id[gid] = grp
            return self._snapshot_group(grp)

    def invite_to_group(self, inviter_id: int, invitee_id: int, region: str) -> dict[str, object]:
        with self.lock:
            aid = int(inviter_id)
            grp = self._groups.get(aid)
            if grp is None:
                grp = self.create_group(aid, region, group_mode=3)
                grp = self._groups[aid]
            self._pending_invites[int(invitee_id)] = int(grp["group_id"])
            return self._snapshot_group(grp)

    def accept_group_invite(self, invitee_id: int, group_id: int) -> dict[str, object] | None:
        with self.lock:
            aid = int(invitee_id)
            gid = int(group_id) or int(self._pending_invites.get(aid, 0))
            self._pending_invites.pop(aid, None)
            grp = self._groups_by_id.get(gid)
            if grp is None:
                return None
            max_members = 4 if int(grp.get("group_mode", 1)) >= 3 else (2 if int(grp.get("group_mode", 1)) == 2 else 4)
            members = grp["members"]
            if aid not in members and len(members) >= max_members:
                return None
            old = self._groups.get(aid)
            if old is not None and old is not grp:
                self.leave_group(aid)
            if aid not in members:
                members[aid] = {"role": 0, "ready": False, "join_time": int(time.time())}
            self._groups[aid] = grp
            return self._snapshot_group(grp)

    def refuse_group_invite(self, invitee_id: int) -> None:
        with self.lock:
            self._pending_invites.pop(int(invitee_id), None)

    def change_group(
        self,
        account_id: int,
        region: str,
        *,
        auto_group: bool | None = None,
        group_mode: int | None = None,
        game_mode: int | None = None,
        map_ids: list[int] | None = None,
        is_ranking_match: bool | None = None,
    ) -> dict[str, object]:
        with self.lock:
            aid = int(account_id)
            grp = self._groups.get(aid)
            if grp is None:
                return self.create_group(
                    aid,
                    region,
                    is_ranking_match=bool(is_ranking_match) if is_ranking_match is not None else False,
                    map_ids=map_ids or [1],
                    game_mode=int(game_mode) if game_mode else 1,
                    group_mode=int(group_mode) if group_mode is not None else 1,
                )
            if auto_group is not None:
                grp["auto_group"] = bool(auto_group)
            if group_mode is not None:
                grp["group_mode"] = int(group_mode)
            if game_mode is not None and game_mode > 0:
                grp["game_mode"] = int(game_mode)
            if map_ids:
                grp["map_ids"] = list(map_ids)
            if is_ranking_match is not None:
                grp["is_ranking_match"] = bool(is_ranking_match)
            return self._snapshot_group(grp)

    def set_group_ready(self, account_id: int, ready: bool) -> dict[str, object] | None:
        with self.lock:
            aid = int(account_id)
            grp = self._groups.get(aid)
            if grp is None:
                return None
            members = grp.get("members", {})
            if aid in members:
                members[aid]["ready"] = bool(ready)
            if aid == int(grp.get("leader_id", aid)):
                grp["ready"] = bool(ready)
            return self._snapshot_group(grp)

    def leave_group(self, account_id: int) -> tuple[int, dict[str, object] | None]:
        with self.lock:
            aid = int(account_id)
            grp = self._groups.pop(aid, None)
            if grp is None:
                return 0, None
            gid = int(grp["group_id"])
            members = grp.get("members", {})
            members.pop(aid, None)
            if not members:
                self._groups_by_id.pop(gid, None)
                return gid, None
            if int(grp.get("leader_id", 0)) == aid:
                new_leader = next(iter(members.keys()))
                grp["leader_id"] = new_leader
                members[new_leader]["role"] = 1
            return gid, self._snapshot_group(grp)

    def _encode_account_with_presence(
        self,
        account_id: int,
        region: str,
        fallback_nick: str,
        *,
        is_online: bool = False,
        in_game: bool = False,
    ) -> bytes:
        aid = int(account_id)
        prog = self.account_progress(aid)
        nick = self.nickname_for(aid, fallback_nick)
        rstate = current_rank_state(
            db_rank=int(prog["rank"]),
            db_max_rank=int(prog["max_rank"]),
            db_points=int(prog["ranking_points"]),
        )
        pstate = normalized_profile_state(self, aid)
        status = 2 if in_game else (1 if is_online else 0)
        presence = _field_varint(1, aid) + _field_bytes(2, region) + _field_varint(3, status)
        return b"".join(
            [
                _field_varint(1, aid),
                _field_varint(2, 1),
                _field_bytes(3, nick),
                _field_bytes(6, region),
                _field_varint(8, int(prog["level"])),
                _field_varint(9, int(prog["exp"])),
                _field_varint(10, int(time.time())),
                _field_varint(18, rstate["rank"]),
                _field_varint(19, rstate["points"]),
                _field_varint(23, int(pstate["banner_id"])),
                _field_varint(24, int(pstate["head_pic"])),
                _field_bytes(25, presence),
            ]
        )

    def friend_ids(self, account_id: int) -> list[int]:
        with self.lock, self._connect() as db:
            rows = db.execute(
                "SELECT friend_id FROM friends WHERE account_id = ? ORDER BY created_at DESC",
                (int(account_id),),
            ).fetchall()
        return [int(r[0]) for r in rows]

    def friend_request_adders(self, account_id: int) -> list[int]:
        with self.lock, self._connect() as db:
            rows = db.execute(
                "SELECT adder FROM friend_requests WHERE addee = ? ORDER BY created_at DESC",
                (int(account_id),),
            ).fetchall()
        return [int(r[0]) for r in rows]

    def add_friend_request(self, adder: int, addee: int) -> bool:
        a, b = int(adder), int(addee)
        if a <= 0 or b <= 0 or a == b:
            return False
        now = int(time.time())
        with self.lock, self._connect() as db:
            already = db.execute(
                "SELECT 1 FROM friends WHERE account_id = ? AND friend_id = ?",
                (a, b),
            ).fetchone()
            if already:
                return False
            db.execute(
                "INSERT OR IGNORE INTO friend_requests(adder, addee, created_at) VALUES(?,?,?)",
                (a, b, now),
            )
        return True

    def confirm_friend_request(self, adder: int, addee: int) -> None:
        a, b = int(adder), int(addee)
        now = int(time.time())
        with self.lock, self._connect() as db:
            db.execute("DELETE FROM friend_requests WHERE adder = ? AND addee = ?", (a, b))
            db.execute("DELETE FROM friend_requests WHERE adder = ? AND addee = ?", (b, a))
            db.execute("INSERT OR IGNORE INTO friends(account_id, friend_id, created_at) VALUES(?,?,?)", (a, b, now))
            db.execute("INSERT OR IGNORE INTO friends(account_id, friend_id, created_at) VALUES(?,?,?)", (b, a, now))

    def decline_friend_request(self, adder: int, addee: int) -> None:
        with self.lock, self._connect() as db:
            db.execute("DELETE FROM friend_requests WHERE adder = ? AND addee = ?", (int(adder), int(addee)))

    def remove_friend(self, remover: int, removee: int) -> None:
        a, b = int(remover), int(removee)
        with self.lock, self._connect() as db:
            db.execute("DELETE FROM friends WHERE account_id = ? AND friend_id = ?", (a, b))
            db.execute("DELETE FROM friends WHERE account_id = ? AND friend_id = ?", (b, a))

    def get_broadcast_state(self, account_id: int) -> tuple[bool, list[int]]:
        with self.lock, self._connect() as db:
            self._ensure_account(db, account_id)
            row = db.execute(
                "SELECT broadcast_switch, closed_chests_json FROM broadcast_state WHERE account_id=?",
                (account_id,),
            ).fetchone()
        return bool(int(row["broadcast_switch"])), [int(x) for x in json.loads(row["closed_chests_json"])]

    def set_broadcast_switch(self, account_id: int, enabled: bool) -> None:
        with self.lock, self._connect() as db:
            self._ensure_account(db, account_id)
            db.execute(
                "UPDATE broadcast_state SET broadcast_switch=? WHERE account_id=?",
                (1 if enabled else 0, account_id),
            )

    def set_broadcast_sub_switch(self, account_id: int, chest_id: int, enabled: bool) -> None:
        with self.lock, self._connect() as db:
            self._ensure_account(db, account_id)
            row = db.execute(
                "SELECT closed_chests_json FROM broadcast_state WHERE account_id=?",
                (account_id,),
            ).fetchone()
            closed = {int(x) for x in json.loads(row["closed_chests_json"])}
            if enabled:
                closed.discard(int(chest_id))
            else:
                closed.add(int(chest_id))
            db.execute(
                "UPDATE broadcast_state SET closed_chests_json=? WHERE account_id=?",
                (json.dumps(sorted(closed)), account_id),
            )

    def _encode_award_data(self, awards: dict[str, object]) -> bytes:
        items_bytes = [
            _encode_item(
                {
                    "item_id": int(it["item_id"]),
                    "cnt": int(it.get("cnt", 1)),
                    "item_type": int(it.get("item_type", 0)),
                    "item_sub_type": int(it.get("item_sub_type", 0)),
                }
            )
            for it in awards.get("items", [])
        ]
        parts = [_field_bytes(1, b) for b in items_bytes]
        parts.append(_field_varint(2, int(awards.get("coins", 0))))
        parts.append(_field_varint(3, int(awards.get("gems", 0))))
        parts.append(_field_varint(4, int(awards.get("exps", 0))))
        return b"".join(parts)

    def mail_list_response(self, account_id: int, nickname: str) -> bytes:
        with self.lock, self._connect() as db:
            self._ensure_account(db, account_id)
            rows = db.execute(
                "SELECT * FROM mails WHERE account_id=? AND status != 2 ORDER BY mail_id ASC",
                (account_id,),
            ).fetchall()
        mails: list[bytes] = []
        sender = _field_varint(1, 0) + _field_bytes(2, "System")
        for row in rows:
            awards = json.loads(str(row["awards_json"]))
            award_data = self._encode_award_data(awards)
            attachment = _field_bytes(1, award_data)
            mail_bytes = b"".join(
                [
                    _field_varint(1, int(row["mail_id"])),
                    _field_varint(2, int(row["type"])),
                    _field_bytes(3, str(row["title"])),
                    _field_bytes(4, str(row["content"])),
                    _field_bytes(5, sender),
                    _field_bytes(6, attachment),
                    _field_varint(7, int(row["receive_time"])),
                    _field_varint(8, int(row["status"])),
                    _field_varint(9, int(row["source"])),
                    _field_varint(10, int(row["action_type"])),
                ]
            )
            mails.append(_field_bytes(1, mail_bytes))
        return b"".join(mails)

    def read_mail_response(self, account_id: int, mail_ids: list[int], status: int) -> bytes:
        total_coins = 0
        total_gems = 0
        total_exps = 0
        granted_items: list[dict[str, int]] = []
        with self.lock, self._connect() as db:
            db.execute("BEGIN IMMEDIATE")
            self._ensure_account(db, account_id)
            target_ids = mail_ids
            if not target_ids:
                rows = db.execute(
                    "SELECT mail_id FROM mails WHERE account_id=? AND status=0",
                    (account_id,),
                ).fetchall()
                target_ids = [int(r["mail_id"]) for r in rows]
            for mid in target_ids:
                row = db.execute(
                    "SELECT * FROM mails WHERE account_id=? AND mail_id=?",
                    (account_id, int(mid)),
                ).fetchone()
                if row is None:
                    continue
                cur_status = int(row["status"])
                new_status = status if status in (1, 2) else 1
                if cur_status == 0 and new_status == 1 and int(row["action_type"]) == 0:
                    awards = json.loads(str(row["awards_json"]))
                    total_coins += int(awards.get("coins", 0))
                    total_gems += int(awards.get("gems", 0))
                    total_exps += int(awards.get("exps", 0))
                    for it in awards.get("items", []):
                        iid = int(it["item_id"])
                        cnt = int(it.get("cnt", 1))
                        itype = int(it.get("item_type", 0))
                        istype = int(it.get("item_sub_type", 0))
                        db.execute(
                            """INSERT INTO inventory(account_id, item_id, cnt, item_type, item_sub_type)
                               VALUES (?, ?, ?, ?, ?)
                               ON CONFLICT(account_id, item_id) DO UPDATE SET cnt = cnt + excluded.cnt""",
                            (account_id, iid, cnt, itype, istype),
                        )
                        granted_items.append(
                            {"item_id": iid, "cnt": cnt, "item_type": itype, "item_sub_type": istype}
                        )
                db.execute(
                    "UPDATE mails SET status=? WHERE account_id=? AND mail_id=?",
                    (new_status, account_id, int(mid)),
                )
            if total_coins or total_gems:
                db.execute(
                    "UPDATE wallet SET coins=coins+?, gems=gems+? WHERE account_id=?",
                    (total_coins, total_gems, account_id),
                )
            if total_exps:
                row_exp = db.execute(
                    "SELECT exp FROM account_progress WHERE account_id=?",
                    (account_id,),
                ).fetchone()
                new_exp = int(row_exp["exp"]) + total_exps
                new_level = _level_for_exp(new_exp)
                db.execute(
                    "UPDATE account_progress SET exp=?, level=? WHERE account_id=?",
                    (new_exp, new_level, account_id),
                )
        award_data = self._encode_award_data(
            {"items": granted_items, "coins": total_coins, "gems": total_gems, "exps": total_exps}
        )
        return _field_bytes(1, award_data)

    def activity_info_list(self, account_id: int) -> bytes:
        with self.lock, self._connect() as db:
            self._ensure_account(db, account_id)
            for item in DEFAULT_ACTIVITIES:
                db.execute(
                    """INSERT OR IGNORE INTO activity_progress(account_id, activity_id, progress, state)
                       VALUES (?, ?, ?, 1)""",
                    (account_id, int(item["activity_id"]), int(item["cdt_value"])),
                )
            rows = db.execute(
                "SELECT activity_id, progress, state FROM activity_progress WHERE account_id=? ORDER BY activity_id ASC",
                (account_id,),
            ).fetchall()
        infos = []
        for row in rows:
            infos.append(
                _field_bytes(
                    1,
                    b"".join(
                        [
                            _field_varint(1, int(row["activity_id"])),
                            _field_varint(2, int(row["progress"])),
                            _field_varint(3, int(row["state"])),
                        ]
                    ),
                )
            )
        return b"".join(infos)

    def claim_activity_rewards(self, account_id: int, activity_ids: list[int]) -> bytes:
        by_id = {int(a["activity_id"]): a for a in DEFAULT_ACTIVITIES}
        award_messages: list[bytes] = []
        with self.lock, self._connect() as db:
            db.execute("BEGIN IMMEDIATE")
            self._ensure_account(db, account_id)
            for aid in activity_ids:
                desc = by_id.get(int(aid))
                if desc is None:
                    continue
                db.execute(
                    """INSERT OR IGNORE INTO activity_progress(account_id, activity_id, progress, state)
                       VALUES (?, ?, ?, 1)""",
                    (account_id, int(aid), int(desc["cdt_value"])),
                )
                row = db.execute(
                    "SELECT state FROM activity_progress WHERE account_id=? AND activity_id=?",
                    (account_id, int(aid)),
                ).fetchone()
                if row is None or int(row["state"]) == 2:
                    continue
                coins = 0
                gems = 0
                exps = 0
                items: list[dict[str, int]] = []
                for aw_type, aw_id, aw_num in desc["awards"]:
                    if aw_type == 2:
                        coins += aw_num
                    elif aw_type == 3:
                        gems += aw_num
                    elif aw_type == 5:
                        exps += aw_num
                    else:
                        db.execute(
                            """INSERT INTO inventory(account_id, item_id, cnt, item_type, item_sub_type)
                               VALUES (?, ?, ?, 0, 0)
                               ON CONFLICT(account_id, item_id) DO UPDATE SET cnt = cnt + excluded.cnt""",
                            (account_id, aw_id, aw_num),
                        )
                        items.append({"item_id": aw_id, "cnt": aw_num})
                if coins or gems:
                    db.execute(
                        "UPDATE wallet SET coins=coins+?, gems=gems+? WHERE account_id=?",
                        (coins, gems, account_id),
                    )
                if exps:
                    row_exp = db.execute(
                        "SELECT exp FROM account_progress WHERE account_id=?",
                        (account_id,),
                    ).fetchone()
                    new_exp = int(row_exp["exp"]) + exps
                    db.execute(
                        "UPDATE account_progress SET exp=?, level=? WHERE account_id=?",
                        (new_exp, _level_for_exp(new_exp), account_id),
                    )
                db.execute(
                    "UPDATE activity_progress SET state=2 WHERE account_id=? AND activity_id=?",
                    (account_id, int(aid)),
                )
                award_messages.append(
                    _field_bytes(1, self._encode_award_data({"items": items, "coins": coins, "gems": gems, "exps": exps}))
                )
        return b"".join(award_messages)

    def _encode_clan_info_row(self, db: sqlite3.Connection, row: sqlite3.Row) -> bytes:
        cid = int(row["clan_id"])
        member_rows = db.execute(
            "SELECT account_id, member_type FROM clan_members WHERE clan_id=?",
            (cid,),
        ).fetchall()
        member_num = len(member_rows)
        vice_captains = [int(r["account_id"]) for r in member_rows if int(r["member_type"]) == 2]
        now = int(time.time())
        fields = [
            _field_varint(1, cid),
            _field_bytes(2, str(row["clan_name"])),
            _field_varint(3, int(row["create_at"])),
            _field_varint(4, int(row["captain_id"])),
            _field_varint(5, int(row["clan_level"])),
            _field_varint(6, int(row["capacity"])),
            _field_varint(7, max(1, member_num)),
            _field_varint(8, int(row["entry_level"])),
            _field_varint(9, int(row["entry_type"])),
            _field_varint(10, int(row["clan_logo"])),
            _field_bytes(11, str(row["announcement"])),
            _field_bytes(12, str(row["slogan"])),
            _field_bytes(13, str(row["region"])),
            _field_bytes(14, b""),
            _pack_uints(15, vice_captains),
            _field_varint(16, int(row["honor_point"])),
            _field_varint(17, int(row["race_point"])),
            _field_varint(18, now),
            _field_varint(19, 0),
        ]
        return b"".join(fields)

    def _clan_member_basic(self, db: sqlite3.Connection, account_id: int, fallback_nick: str, region: str) -> bytes:
        nick_row = db.execute(
            "SELECT nickname FROM local_account_profile WHERE account_id=?",
            (account_id,),
        ).fetchone()
        nick = str(nick_row["nickname"]) if nick_row else fallback_nick
        prog = db.execute(
            """SELECT p.level, p.exp, COALESCE(c.clan_name, '') AS clan_name
               FROM account_progress p LEFT JOIN clans c ON c.clan_id=p.clan_id
               WHERE p.account_id=?""",
            (account_id,),
        ).fetchone()
        sel = db.execute(
            "SELECT banner_id, head_pic FROM selected_items_state WHERE account_id=?",
            (account_id,),
        ).fetchone()
        return build_account_info_basic(
            account_id,
            nick,
            region,
            banner_id=int(sel["banner_id"]) if sel else 0,
            head_pic=int(sel["head_pic"]) if sel else 0,
            level=int(prog["level"]) if prog else 1,
            exp=int(prog["exp"]) if prog else 0,
            clan_name=str(prog["clan_name"]) if prog else "",
        )

    def get_clan_info_bytes(self, clan_id: int) -> bytes:
        with self.lock, self._connect() as db:
            row = db.execute("SELECT * FROM clans WHERE clan_id=?", (clan_id,)).fetchone()
            if row is None:
                return b""
            return self._encode_clan_info_row(db, row)

    def search_clans_bundle(self, query: str = "", exact: bool = False) -> bytes:
        with self.lock, self._connect() as db:
            if query:
                if exact:
                    rows = db.execute(
                        "SELECT * FROM clans WHERE LOWER(clan_name)=LOWER(?) ORDER BY honor_point DESC LIMIT 20",
                        (query,),
                    ).fetchall()
                else:
                    rows = db.execute(
                        "SELECT * FROM clans WHERE LOWER(clan_name) LIKE LOWER(?) ORDER BY honor_point DESC LIMIT 20",
                        (f"%{query}%",),
                    ).fetchall()
            else:
                rows = db.execute(
                    "SELECT * FROM clans ORDER BY honor_point DESC LIMIT 20"
                ).fetchall()
            return b"".join(_field_bytes(1, self._encode_clan_info_row(db, r)) for r in rows)

    def create_clan(
        self,
        account_id: int,
        clan_name: str,
        slogan: str,
        announcement: str,
        entry_type: int,
        region: str,
        nickname: str,
    ) -> bytes:
        clean_name = " ".join(clan_name.split())[:24] or f"Guild{account_id}"
        now = int(time.time())
        with self.lock, self._connect() as db:
            db.execute("BEGIN IMMEDIATE")
            self._ensure_account(db, account_id)
            db.execute(
                "INSERT OR IGNORE INTO local_account_profile(account_id, nickname) VALUES (?, ?)",
                (account_id, nickname),
            )
            existing = db.execute(
                "SELECT clan_id FROM account_progress WHERE account_id=?",
                (account_id,),
            ).fetchone()
            if existing and int(existing["clan_id"]) > 0:
                row = db.execute("SELECT * FROM clans WHERE clan_id=?", (int(existing["clan_id"]),)).fetchone()
                if row is not None:
                    return self._encode_clan_info_row(db, row)
            name_taken = db.execute(
                "SELECT clan_id FROM clans WHERE LOWER(clan_name)=LOWER(?)",
                (clean_name,),
            ).fetchone()
            if name_taken:
                clean_name = f"{clean_name[:18]}{secrets.randbelow(900) + 100}"
            cur = db.execute(
                """INSERT INTO clans(
                       clan_name, captain_id, create_at, clan_level, capacity, entry_level,
                       entry_type, clan_logo, announcement, slogan, region, honor_point, race_point
                   ) VALUES (?, ?, ?, 1, 20, 1, ?, 1, ?, ?, ?, 100, 100)""",
                (clean_name, account_id, now, entry_type if entry_type in (1, 2) else 2, announcement or "Welcome to our Guild!", slogan or "Play together!", region),
            )
            cid = int(cur.lastrowid)
            db.execute(
                """INSERT OR REPLACE INTO clan_members(
                       clan_id, account_id, member_type, join_at, honor_point, race_point, last_gain_rp_at
                   ) VALUES (?, ?, 3, ?, 100, 100, ?)""",
                (cid, account_id, now, now),
            )
            db.execute("UPDATE account_progress SET clan_id=? WHERE account_id=?", (cid, account_id))
            row = db.execute("SELECT * FROM clans WHERE clan_id=?", (cid,)).fetchone()
            return self._encode_clan_info_row(db, row)

    def get_clan_members_bytes(self, clan_id: int, region: str, fallback_nick: str) -> bytes:
        with self.lock, self._connect() as db:
            rows = db.execute(
                "SELECT * FROM clan_members WHERE clan_id=? ORDER BY member_type DESC, join_at ASC",
                (clan_id,),
            ).fetchall()
            out = []
            for r in rows:
                aid = int(r["account_id"])
                basic = self._clan_member_basic(db, aid, f"Player{aid}" if aid != DEFAULT_ACCOUNT_ID else fallback_nick, region)
                member_bytes = b"".join(
                    [
                        _field_bytes(1, basic),
                        _field_varint(3, int(r["clan_id"])),
                        _field_varint(4, int(r["member_type"])),
                        _field_varint(5, int(r["join_at"])),
                        _field_bytes(6, region),
                        _field_varint(7, int(r["honor_point"])),
                        _field_varint(8, int(r["race_point"])),
                        _field_varint(9, int(r["last_gain_rp_at"])),
                    ]
                )
                out.append(_field_bytes(1, member_bytes))
            return b"".join(out)

    def get_clan_applicants_bytes(self, clan_id: int, region: str) -> bytes:
        with self.lock, self._connect() as db:
            rows = db.execute(
                "SELECT applicant_id FROM clan_applicants WHERE clan_id=? ORDER BY create_at DESC",
                (clan_id,),
            ).fetchall()
            return b"".join(
                _field_bytes(1, self._clan_member_basic(db, int(r["applicant_id"]), f"Player{r['applicant_id']}", region))
                for r in rows
            )

    def request_join_clan(self, account_id: int, clan_id: int, region: str, nickname: str) -> bytes:
        now = int(time.time())
        with self.lock, self._connect() as db:
            db.execute("BEGIN IMMEDIATE")
            self._ensure_account(db, account_id)
            db.execute(
                "INSERT OR IGNORE INTO local_account_profile(account_id, nickname) VALUES (?, ?)",
                (account_id, nickname),
            )
            row = db.execute("SELECT * FROM clans WHERE clan_id=?", (clan_id,)).fetchone()
            if row is None:
                return b""
            db.execute("DELETE FROM clan_members WHERE account_id=?", (account_id,))
            if int(row["entry_type"]) == 1:
                db.execute(
                    "INSERT OR REPLACE INTO clan_applicants(clan_id, applicant_id, create_at) VALUES (?, ?, ?)",
                    (clan_id, account_id, now),
                )
                return b""
            db.execute(
                """INSERT OR REPLACE INTO clan_members(
                       clan_id, account_id, member_type, join_at, honor_point, race_point, last_gain_rp_at
                   ) VALUES (?, ?, 1, ?, 0, 0, ?)""",
                (clan_id, account_id, now, now),
            )
            db.execute("UPDATE account_progress SET clan_id=? WHERE account_id=?", (clan_id, account_id))
            db.execute("DELETE FROM clan_applicants WHERE applicant_id=?", (account_id,))
            return _field_varint(1, clan_id)

    def process_clan_application(self, clan_id: int, applicant_id: int, approve: bool) -> None:
        now = int(time.time())
        with self.lock, self._connect() as db:
            db.execute("BEGIN IMMEDIATE")
            db.execute("DELETE FROM clan_applicants WHERE clan_id=? AND applicant_id=?", (clan_id, applicant_id))
            if approve:
                db.execute("DELETE FROM clan_members WHERE account_id=?", (applicant_id,))
                db.execute(
                    """INSERT OR REPLACE INTO clan_members(
                           clan_id, account_id, member_type, join_at, honor_point, race_point, last_gain_rp_at
                       ) VALUES (?, ?, 1, ?, 0, 0, ?)""",
                    (clan_id, applicant_id, now, now),
                )
                db.execute("UPDATE account_progress SET clan_id=? WHERE account_id=?", (clan_id, applicant_id))

    def modify_clan_info(self, clan_id: int, announcement: str, slogan: str, entry_type: int) -> None:
        with self.lock, self._connect() as db:
            if announcement:
                db.execute("UPDATE clans SET announcement=? WHERE clan_id=?", (announcement, clan_id))
            if slogan:
                db.execute("UPDATE clans SET slogan=? WHERE clan_id=?", (slogan, clan_id))
            if entry_type in (1, 2):
                db.execute("UPDATE clans SET entry_type=? WHERE clan_id=?", (entry_type, clan_id))

    def modify_clan_name(self, clan_id: int, clan_name: str) -> None:
        clean = " ".join(clan_name.split())[:24]
        if not clean:
            return
        with self.lock, self._connect() as db:
            db.execute("UPDATE clans SET clan_name=? WHERE clan_id=?", (clean, clan_id))

    def quit_clan(self, account_id: int, clan_id: int) -> None:
        with self.lock, self._connect() as db:
            db.execute("BEGIN IMMEDIATE")
            db.execute("DELETE FROM clan_members WHERE clan_id=? AND account_id=?", (clan_id, account_id))
            db.execute("UPDATE account_progress SET clan_id=0 WHERE account_id=?", (account_id,))

    def dismiss_clan(self, clan_id: int) -> None:
        with self.lock, self._connect() as db:
            db.execute("BEGIN IMMEDIATE")
            db.execute("UPDATE account_progress SET clan_id=0 WHERE clan_id=?", (clan_id,))
            db.execute("DELETE FROM clan_members WHERE clan_id=?", (clan_id,))
            db.execute("DELETE FROM clan_applicants WHERE clan_id=?", (clan_id,))
            db.execute("DELETE FROM clans WHERE clan_id=?", (clan_id,))

    def extend_clan_scale(self, clan_id: int) -> bytes:
        with self.lock, self._connect() as db:
            db.execute("BEGIN IMMEDIATE")
            db.execute(
                "UPDATE clans SET capacity=capacity+5, extended_times=extended_times+1 WHERE clan_id=?",
                (clan_id,),
            )
            row = db.execute("SELECT capacity, extended_times FROM clans WHERE clan_id=?", (clan_id,)).fetchone()
            cap = int(row["capacity"]) if row else 25
            ext = int(row["extended_times"]) if row else 1
        return _field_varint(1, clan_id) + _field_varint(2, cap) + _field_varint(3, ext)

    def _signin_rewards_bytes(self, clan_level: int, signed_mask: int, claimed_mask: int) -> bytes:
        rewards: list[bytes] = []
        for wd in range(7):
            bit = 1 << wd
            if claimed_mask & bit:
                status = 2
            elif signed_mask & bit:
                status = 1
            else:
                status = 0
            award_desc = b"".join(
                [
                    _field_varint(1, 2),
                    _field_varint(2, 0),
                    _field_varint(3, 500 * (wd + 1)),
                    _field_varint(4, 0),
                    _field_varint(5, 0),
                    _field_varint(6, 0),
                ]
            )
            desc = b"".join(
                [
                    _field_varint(1, 1),
                    _field_varint(2, max(1, clan_level)),
                    _field_varint(3, wd),
                    _field_bytes(4, award_desc),
                ]
            )
            rewards.append(_field_bytes(1, _field_bytes(1, desc) + _field_varint(2, status)))
        return b"".join(rewards) + _field_varint(2, 0)

    def clan_signin(self, account_id: int, do_sign_in: bool) -> bytes:
        csharp_wd = (datetime.datetime.now().weekday() + 1) % 7
        with self.lock, self._connect() as db:
            db.execute("BEGIN IMMEDIATE")
            self._ensure_account(db, account_id)
            row = db.execute(
                """SELECT m.clan_id, m.signin_mask, m.signin_claimed_mask, c.clan_level
                   FROM clan_members m JOIN clans c ON c.clan_id=m.clan_id
                   WHERE m.account_id=?""",
                (account_id,),
            ).fetchone()
            if row is None:
                return self._signin_rewards_bytes(1, 1 << csharp_wd if do_sign_in else 0, 0)
            signed_mask = int(row["signin_mask"])
            claimed_mask = int(row["signin_claimed_mask"])
            if do_sign_in:
                signed_mask |= 1 << csharp_wd
                db.execute(
                    "UPDATE clan_members SET signin_mask=?, honor_point=honor_point+50 WHERE clan_id=? AND account_id=?",
                    (signed_mask, int(row["clan_id"]), account_id),
                )
                db.execute(
                    "UPDATE clans SET honor_point=honor_point+50 WHERE clan_id=?",
                    (int(row["clan_id"]),),
                )
            return self._signin_rewards_bytes(int(row["clan_level"]), signed_mask, claimed_mask)

    def clan_signin_rewards_by_level(self, account_id: int, clan_level: int) -> bytes:
        with self.lock, self._connect() as db:
            row = db.execute(
                "SELECT signin_mask, signin_claimed_mask FROM clan_members WHERE account_id=?",
                (account_id,),
            ).fetchone()
            signed_mask = int(row["signin_mask"]) if row else 0
            claimed_mask = int(row["signin_claimed_mask"]) if row else 0
        return self._signin_rewards_bytes(clan_level, signed_mask, claimed_mask)

    def claim_signin_reward(self, account_id: int) -> bytes:
        csharp_wd = (datetime.datetime.now().weekday() + 1) % 7
        with self.lock, self._connect() as db:
            db.execute("BEGIN IMMEDIATE")
            row = db.execute(
                """SELECT m.clan_id, m.signin_mask, m.signin_claimed_mask, c.clan_level
                   FROM clan_members m JOIN clans c ON c.clan_id=m.clan_id
                   WHERE m.account_id=?""",
                (account_id,),
            ).fetchone()
            if row is None:
                return b""
            signed_mask = int(row["signin_mask"]) | (1 << csharp_wd)
            claimed_mask = int(row["signin_claimed_mask"]) | (1 << csharp_wd)
            db.execute(
                "UPDATE clan_members SET signin_mask=?, signin_claimed_mask=? WHERE clan_id=? AND account_id=?",
                (signed_mask, claimed_mask, int(row["clan_id"]), account_id),
            )
            db.execute(
                "UPDATE wallet SET coins=coins+? WHERE account_id=?",
                (500 * (csharp_wd + 1), account_id),
            )
            return self._signin_rewards_bytes(int(row["clan_level"]), signed_mask, claimed_mask)

    def clan_race_info(self, account_id: int, clan_id: int, region: str) -> bytes:
        with self.lock, self._connect() as db:
            if clan_id <= 0:
                p = db.execute("SELECT clan_id FROM account_progress WHERE account_id=?", (account_id,)).fetchone()
                clan_id = int(p["clan_id"]) if p else 0
            row = db.execute("SELECT * FROM clans WHERE clan_id=?", (clan_id,)).fetchone()
            rp = int(row["race_point"]) if row else 500
            claimed_stage = int(row["claimed_race_stage"]) if row else 0
        opening = b"".join(
            [
                _field_bytes(1, region),
                _field_varint(2, 0),
                _field_bytes(3, "00:00:00"),
                _field_varint(4, 6),
                _field_bytes(5, "23:59:59"),
            ]
        )
        stages = [(1, 100, 100, 100, 500), (2, 300, 200, 200, 1000), (3, 500, 300, 400, 2000)]
        reward_descs = []
        for st_id, min_rp, cost_rp, hon, coins_amt in stages:
            aw = b"".join(
                [
                    _field_varint(1, 2),
                    _field_varint(2, 0),
                    _field_varint(3, coins_amt),
                    _field_varint(4, 0),
                    _field_varint(5, 0),
                    _field_varint(6, 0),
                ]
            )
            reward_descs.append(
                _field_bytes(
                    4,
                    b"".join(
                        [
                            _field_varint(1, st_id),
                            _field_varint(2, min_rp),
                            _field_varint(3, cost_rp),
                            _field_varint(4, hon),
                            _field_bytes(5, aw),
                            _field_bytes(6, aw),
                        ]
                    ),
                )
            )
        exchanges = []
        if claimed_stage > 0:
            exchanges.append(
                _field_bytes(
                    7,
                    _field_varint(1, account_id)
                    + _field_varint(2, claimed_stage)
                    + _field_varint(3, int(time.time())),
                )
            )
        week_id = int(datetime.datetime.now().strftime("%Y%W"))
        return b"".join(
            [
                _field_bytes(1, opening),
                _field_varint(2, 3),
                _field_varint(3, 1),
                *reward_descs,
                _field_varint(5, rp),
                _field_varint(6, week_id),
                *exchanges,
                _field_varint(9, 0),
            ]
        )

    def claim_clan_race_award(self, account_id: int, clan_id: int, stage: int, region: str) -> bytes:
        with self.lock, self._connect() as db:
            db.execute("BEGIN IMMEDIATE")
            if clan_id <= 0:
                p = db.execute("SELECT clan_id FROM account_progress WHERE account_id=?", (account_id,)).fetchone()
                clan_id = int(p["clan_id"]) if p else 0
            if clan_id > 0:
                db.execute(
                    "UPDATE clans SET claimed_race_stage=?, honor_point=honor_point+200 WHERE clan_id=?",
                    (max(1, stage), clan_id),
                )
            db.execute("UPDATE wallet SET coins=coins+1000 WHERE account_id=?", (account_id,))
        return self.clan_race_info(account_id, clan_id, region)

    def clan_leaderboard(self, account_id: int) -> bytes:
        with self.lock, self._connect() as db:
            rows = db.execute("SELECT * FROM clans ORDER BY honor_point DESC LIMIT 20").fetchall()
            prog = db.execute("SELECT clan_id FROM account_progress WHERE account_id=?", (account_id,)).fetchone()
            my_cid = int(prog["clan_id"]) if prog else 0
            items: list[bytes] = []
            self_item = b""
            for pos, row in enumerate(rows, 1):
                cid = int(row["clan_id"])
                cinfo = self._encode_clan_info_row(db, row)
                prof = _field_bytes(1, cinfo)
                item = b"".join(
                    [
                        _field_varint(1, cid),
                        _field_double(2, float(row["honor_point"])),
                        _field_bytes(3, prof),
                        _field_varint(4, pos),
                    ]
                )
                items.append(_field_bytes(1, item))
                if cid == my_cid:
                    self_item = item
            if self_item:
                items.append(_field_bytes(2, self_item))
            return b"".join(items)

    def battle_player_profile(
        self, account_id: int, fallback_nickname: str = "LocalPlayer"
    ) -> dict[str, object]:
        with self.lock, self._connect() as db:
            self._ensure_account(db, account_id)
            sel = db.execute(
                "SELECT * FROM selected_items_state WHERE account_id=?", (account_id,)
            ).fetchone()
            avatar_id = int(sel["avatar_id"]) if sel else 101000001
            outfit = db.execute(
                "SELECT skin_color,clothes_json FROM avatar_outfits WHERE account_id=? AND avatar_id=?",
                (account_id, avatar_id),
            ).fetchone()
            prog = db.execute(
                "SELECT level,exp,clan_id,rank,ranking_points FROM account_progress WHERE account_id=?",
                (account_id,),
            ).fetchone()
            clan_name = ""
            if prog and int(prog["clan_id"]) > 0:
                crow = db.execute(
                    "SELECT clan_name FROM clans WHERE clan_id=?", (int(prog["clan_id"]),)
                ).fetchone()
                if crow:
                    clan_name = str(crow["clan_name"])
            skill_rows = db.execute(
                "SELECT skill_id FROM avatar_skills WHERE account_id=? AND avatar_id=? AND skill_id>0 ORDER BY slot_id",
                (account_id, avatar_id),
            ).fetchall()
            nrow = db.execute(
                "SELECT nickname FROM local_account_profile WHERE account_id=?", (account_id,)
            ).fetchone()
        nick = str(nrow["nickname"]) if nrow else fallback_nickname
        clothes_src = outfit["clothes_json"] if outfit else (sel["clothes_json"] if sel else "[]")
        skin_color = int(outfit["skin_color"] if outfit else (sel["skin_color"] if sel else 0))
        rstate = current_rank_state(
            db_rank=int(prog["rank"]) if prog else 1,
            db_points=int(prog["ranking_points"]) if prog else RANK_STARTING_POINTS,
        )
        return {
            "nickname": nick,
            "avatar_id": avatar_id,
            "skin_color": skin_color,
            "clothes": [int(c) for c in json.loads(str(clothes_src))],
            "skills": [int(sr["skill_id"]) for sr in skill_rows],
            "banner_id": int(sel["banner_id"]) if sel else 901000001,
            "head_pic": int(sel["head_pic"]) if sel else 902000001,
            "clan_name": clan_name,
            "season_rank": rstate["rank"],
            "level": int(prog["level"]) if prog else 1,
            "slots": [int(s) for s in json.loads(str(sel["slots_json"]))] if sel else [],
            "loadouts": [int(s) for s in json.loads(str(sel["loadouts_json"]))] if sel else [],
            "has_elite_pass": True,
            "ep_badge_cnt": 50,
            "ep_badge_id": 0,
            "ep_gold_bonus": 0,
            "show_rank": True,
            "shows": ([int(s) for s in json.loads(str(sel["shows_json"]))] if sel else []) or [DEFAULT_LOBBY_SHOW_WEAPON_ID],
            "group_name": "",
            "group_icon": 0,
        }

    def record_match_result(self, account_id: int, stats: dict[str, object]) -> dict[str, int]:
        coins_gain = max(0, int(stats.get("coins_gain", 0)))
        exp_gain = max(0, int(stats.get("exp_gain", 0)))
        match_mode = int(stats.get("match_mode", 1))
        rp_delta = int(stats.get("rp_delta", 0)) if match_mode == 2 else 0
        with self.lock, self._connect() as db:
            db.execute("BEGIN IMMEDIATE")
            wallet = self._ensure_account(db, account_id)
            prog = db.execute(
                "SELECT level,exp,rank,max_rank,ranking_points FROM account_progress WHERE account_id=?",
                (account_id,),
            ).fetchone()
            coins_before = int(wallet["coins"])
            coins_after = coins_before + coins_gain
            exp_before = int(prog["exp"]) if prog else 0
            level_before = int(prog["level"]) if prog else 1
            exp_after = exp_before + exp_gain
            level_after = _level_for_exp(exp_after)
            rank_before = max(1, int(prog["rank"])) if prog else 1
            max_rank_before = max(rank_before, int(prog["max_rank"])) if prog else rank_before
            rp_before = max(RANK_STARTING_POINTS, int(prog["ranking_points"])) if prog else RANK_STARTING_POINTS
            if match_mode == 2:
                rp_after = max(RANK_STARTING_POINTS, rp_before + rp_delta)
                rank_after = _rank_for_points(rp_after)
                max_rank_after = max(max_rank_before, rank_after)
            else:
                rp_after = rp_before
                rank_after = rank_before
                max_rank_after = max_rank_before
            db.execute(
                "UPDATE wallet SET coins=? WHERE account_id=?",
                (coins_after, account_id),
            )
            db.execute(
                """UPDATE account_progress
                   SET exp=?, level=?, rank=?, max_rank=?, ranking_points=?
                   WHERE account_id=?""",
                (exp_after, level_after, rank_after, max_rank_after, rp_after, account_id),
            )
            db.execute(
                """INSERT INTO match_history(
                    account_id,match_id,rank,player_count,kills,damage,survival_time,
                    map_id,game_mode,match_mode,group_mode,created_at,
                    headshots,headshot_kills,knockdowns,moving_distance,
                    coins_gain,exp_gain,rp_before,rp_after,rp_delta,
                    rank_before,rank_after,level_before,level_after,
                    exp_before,exp_after,avatar_id,banner_id,head_pic
                ) VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)""",
                (
                    account_id,
                    int(stats.get("match_id", 0)),
                    int(stats.get("rank", 1)),
                    int(stats.get("player_count", 50)),
                    int(stats.get("kills", 0)),
                    int(stats.get("damage", 0)),
                    int(stats.get("survival_time", 0)),
                    int(stats.get("map_id", 1)),
                    int(stats.get("game_mode", 1)),
                    match_mode,
                    int(stats.get("group_mode", 0)),
                    int(time.time()),
                    int(stats.get("headshots", 0)),
                    int(stats.get("headshot_kills", 0)),
                    int(stats.get("knockdowns", 0)),
                    int(stats.get("moving_distance", 0)),
                    coins_gain,
                    exp_gain,
                    rp_before,
                    rp_after,
                    rp_after - rp_before,
                    rank_before,
                    rank_after,
                    level_before,
                    level_after,
                    exp_before,
                    exp_after,
                    int(stats.get("avatar_id", 101000001)),
                    int(stats.get("banner_id", 901000001)),
                    int(stats.get("head_pic", 902000001)),
                ),
            )
        return {
            "level_before": level_before,
            "level_after": level_after,
            "exp_before": exp_before,
            "exp_after": exp_after,
            "coins_before": coins_before,
            "coins_after": coins_after,
            "rank_before": rank_before,
            "rank_after": rank_after,
            "rp_before": rp_before,
            "rp_after": rp_after,
        }


def build_login_res(
    nickname: str,
    region: str,
    tcp_addr: str,
    tcp_port: int,
    *,
    account_id: int = DEFAULT_ACCOUNT_ID,
    coins: int = STARTING_COINS,
    gems: int = STARTING_GEMS,
    level: int = 1,
    exp: int = 0,
    clan_id: int = 0,
    rank_state: dict[str, int] | None = None,
    include_last_season: bool = False,
) -> bytes:
    now = int(time.time())
    token = f"local-session-{now:x}"



    elite_pass = b"".join(
        [
            _field_varint(1, 1),
            _field_varint(2, 1),
            _field_varint(3, now - 86400),
            _field_varint(4, now + 30 * 86400),
            _field_varint(5, 1),
            _field_varint(6, 1),
            _field_varint(7, 1),
            _field_varint(8, 50),
        ]
    )
    rank_info = build_rank_info_message(
        account_id,
        rank_state=rank_state,
        include_last_season=include_last_season,
    )
    fields = [
        _field_varint(1, account_id),
        _field_varint(2, 1),
        _field_bytes(3, region),
        _field_bytes(4, nickname),
        _field_varint(5, now),
        _field_varint(6, max(1, int(level))),
        _field_varint(7, max(0, int(exp))),
        _field_varint(8, 0),
        _field_varint(9, coins),
        _field_varint(10, gems),
        _field_bytes(14, f"{tcp_addr}:{tcp_port}"),
        _field_bytes(16, ""),
        _field_bytes(17, token),
        _field_varint(18, 86400),
        _field_varint(20, max(0, int(clan_id))),
        _field_varint(23, now),
        _field_bytes(24, region),
        _field_varint(33, 1),
        _field_bytes(34, elite_pass),
        _field_bytes(35, rank_info),
        _field_varint(37, 2),
        _field_bytes(38, ""),
    ]
    return b"".join(fields)


def build_unlock_profile_info_res(avatar_ids: list[int]) -> bytes:
    return b"".join(
        _field_bytes(
            1,
            b"".join(
                [
                    _field_varint(1, avatar_id),
                    _field_varint(2, 1),
                    _field_varint(3, 0),
                    _field_varint(4, 0),
                    _field_varint(5, 0),
                ]
            ),
        )
        for avatar_id in avatar_ids
    )


DEFAULT_ACTIVITIES = [
    {
        "group_id": 101,
        "activity_id": 1001,
        "act_title": "Daily Login Bonus",
        "act_text": "Log in to the local lobby to claim free Diamonds and Gold.",
        "award_context": "Daily Login Reward",
        "image_name": "activity_banner_1.png",
        "activity_type": 0,
        "sort_id": 1,
        "act_tag": 1,
        "cdt_value": 1,
        "table_type": 1,
        "awards": [(3, 0, 200), (2, 0, 5000)],
    },
    {
        "group_id": 101,
        "activity_id": 1002,
        "act_title": "Survivor Supply Drop",
        "act_text": "Claim complimentary Diamond Royale & Gold Royale Vouchers.",
        "award_context": "Supply Voucher Pack",
        "image_name": "activity_banner_1.png",
        "activity_type": 0,
        "sort_id": 2,
        "act_tag": 2,
        "cdt_value": 1,
        "table_type": 1,
        "awards": [(1, 802000001, 3), (1, 802000000, 3)],
    },
    {
        "group_id": 102,
        "activity_id": 2001,
        "act_title": "Luck Royale Carnival",
        "act_text": "Spin Diamond Royale, Gold Royale & Pumpkin Royale today!",
        "award_context": "Carnival Bonus",
        "image_name": "activity_banner_2.png",
        "activity_type": 0,
        "sort_id": 3,
        "act_tag": 2,
        "cdt_value": 1,
        "table_type": 1,
        "awards": [(5, 0, 1000), (3, 0, 150)],
    },
]


def build_activity_desc_res(
    base_url: str = f"http://{DEFAULT_HTTP_HOST}:{DEFAULT_HTTP_PORT}",
    language: str = "en",
) -> bytes:
    now = int(time.time())
    prefix = base_url.rstrip("/")
    descs: list[bytes] = []
    for act in DEFAULT_ACTIVITIES:
        img_url = f"{prefix}/cdn/{act['image_name']}"
        award_msgs = [
            _field_bytes(
                16,
                b"".join(
                    [
                        _field_varint(1, aw_type),
                        _field_varint(2, aw_id),
                        _field_varint(3, aw_num),
                        _field_varint(4, 0),
                        _field_varint(5, 0),
                        _field_varint(6, 0),
                    ]
                ),
            )
            for aw_type, aw_id, aw_num in act["awards"]
        ]
        desc_bytes = b"".join(
            [
                _field_varint(1, int(act["group_id"])),
                _field_varint(2, int(act["activity_id"])),
                _field_bytes(3, str(act["act_title"])),
                _field_bytes(4, str(act["act_text"])),
                _field_bytes(5, str(act["award_context"])),
                _field_bytes(6, img_url),
                _field_bytes(7, img_url),
                _field_varint(8, int(act["activity_type"])),
                _field_varint(9, int(act["sort_id"])),
                _field_varint(10, 1),
                _field_varint(11, int(act["act_tag"])),
                _field_varint(12, 0),
                _field_varint(13, now - 86400),
                _field_varint(14, now + 365 * 86400),
                _field_varint(15, int(act["cdt_value"])),
                *award_msgs,
                _field_varint(18, now - 86400),
                _field_varint(19, int(act["table_type"])),
                _field_bytes(20, "2018-01-01 00:00:00"),
                _field_bytes(21, "2099-12-31 23:59:59"),
            ]
        )
        descs.append(_field_bytes(1, desc_bytes))
    return b"".join(descs)


def build_announcement_res(
    region: str = "BD",
    base_url: str = f"http://{DEFAULT_HTTP_HOST}:{DEFAULT_HTTP_PORT}",
    language: str = "en",
) -> bytes:
    now = int(time.time())
    prefix = base_url.rstrip("/")
    ann1 = b"".join(
        [
            _field_bytes(1, language or "en"),
            _field_varint(2, 1),
            _field_bytes(3, "Free Fire 1.25.3 Local Server Notice"),
            _field_bytes(5, f"{prefix}/cdn/activity_banner_1.png"),
            _field_bytes(6, ""),
            _field_bytes(7, f"{prefix}/cdn/activity_banner_1.png"),
            _field_bytes(8, ""),
            _field_bytes(9, "All lobby features active: Map selection, Squad Mode, Luck Royale, Mailbox 10k EXP, Events & Guilds."),
            _field_varint(10, now - 86400),
            _field_varint(11, now + 365 * 86400),
            _field_bytes(12, region),
            _field_varint(13, 1),
            _field_varint(14, 0),
        ]
    )
    return _field_bytes(1, ann1)


def build_login_desc_res(
    avatar_ids: list[int] | None = None,
    *,
    gacha_res: bytes = b"",
    activity_res: bytes = b"",
    advert_res: bytes = b"",
    ranking_res: bytes = b"",
    avatar_res: bytes = b"",
) -> bytes:
    profile_info = build_unlock_profile_info_res(avatar_ids or [])
    mapping = {
        1: advert_res,
        3: activity_res,
        4: gacha_res,
        5: ranking_res,
        6: profile_info,
        7: avatar_res or build_avatar_skill_slots_res(avatar_ids or []),
    }
    return b"".join(
        _field_bytes(tag, mapping.get(tag, b""))
        for tag in range(1, 14)
    )


def build_login_splash_res(
    store: "LocalStore | None" = None,
    account_id: int = DEFAULT_ACCOUNT_ID,
    region: str = "BD",
    base_url: str = f"http://{DEFAULT_HTTP_HOST}:{DEFAULT_HTTP_PORT}",
) -> bytes:
    announcement_res = build_announcement_res(region, base_url=base_url)
    if store is not None:
        activity_info = store.activity_info_list(account_id)
    else:
        activity = b"".join(
            [
                _field_varint(1, 1001),
                _field_varint(2, 1),
                _field_varint(3, 1),
            ]
        )
        activity_info = _field_bytes(1, activity)
    return b"".join(
        [
            _field_bytes(1, announcement_res),
            _field_bytes(2, b""),
            _field_bytes(3, activity_info),
        ]
    )


def build_cards_and_iap_info_res() -> bytes:
    return b"".join(_field_bytes(tag, b"") for tag in (1, 2))


def _catalog_ids(item_catalog: list[dict[str, int]], item_type: int) -> list[int]:
    return [
        int(item["item_id"])
        for item in item_catalog
        if int(item.get("item_type", 0)) == item_type
    ]


def build_avatar_profile(
    avatar_id: int,
    *,
    selected: bool = True,
    unlocked_level: int = 8,
    skin_color: int = 0,
    clothes: list[int] | None = None,
    equiped_skills: list[tuple[int, int]] | None = None,
) -> bytes:
    fields = [
        _field_varint(1, avatar_id),
        _field_varint(2, unlocked_level),
        _field_varint(3, skin_color),
    ]
    fields.extend(_field_varint(4, item_id) for item_id in clothes or [])
    for slot_id, skill_id in equiped_skills or []:
        slot_msg = _field_varint(1, int(slot_id)) + _field_varint(2, int(skill_id))
        fields.append(_field_bytes(5, slot_msg))
    if selected:
        fields.append(_field_varint(6, 1))
    return b"".join(fields)


def normalized_profile_state(store: LocalStore, account_id: int) -> dict[str, object]:
    profile_state = store.profile_state(account_id)
    if int(profile_state["avatar_id"]) not in store.profile_avatar_ids():
        profile_state = store.set_profile(
            account_id, avatar_id=CLIENT_PROFILE_AVATAR_IDS[0]
        )
    return profile_state


def build_profile_list_res(
    avatar_id: int,
    avatar_ids: list[int] | None = None,
    *,
    skin_color: int = 0,
    clothes: list[int] | None = None,
    skills_by_avatar: dict[int, list[tuple[int, int]]] | None = None,
) -> bytes:
    ids = list(dict.fromkeys(avatar_ids or [avatar_id]))
    if avatar_id not in ids:
        ids.insert(0, avatar_id)
    skills_map = skills_by_avatar or {}
    return b"".join(
        _field_bytes(
            1,
            build_avatar_profile(
                item_id,
                selected=item_id == avatar_id,
                skin_color=skin_color if item_id == avatar_id else 0,
                clothes=clothes if item_id == avatar_id else None,
                equiped_skills=skills_map.get(item_id),
            ),
        )
        for item_id in ids
    )


RANK_TABLE = (
    (1, "Bronze I", 1000, 1100), (2, "Bronze II", 1050, 1200), (3, "Bronze III", 1150, 1300),
    (4, "Silver I", 1250, 1400), (5, "Silver II", 1350, 1500), (6, "Silver III", 1450, 1600),
    (7, "Gold I", 1550, 1725), (8, "Gold II", 1663, 1850), (9, "Gold III", 1788, 1975),
    (10, "Gold IV", 1913, 2100), (11, "Platinum I", 2038, 2225), (12, "Platinum II", 2163, 2350),
    (13, "Platinum III", 2288, 2475), (14, "Platinum IV", 2413, 2600), (15, "Diamond I", 2538, 2750),
    (16, "Diamond II", 2675, 2900), (17, "Diamond III", 2825, 3050), (18, "Diamond IV", 2975, 3200),
    (19, "Heroic", 3125, 6500),
)
RANK_SEASON_ID = 1
RANK_STARTING_POINTS = 1000
_RANK_WARNED: set[str] = set()


def _rank_for_points(points: int) -> int:
    pts = max(RANK_STARTING_POINTS, int(points))
    resolved = 1
    for rank_id, _, lower, _ in RANK_TABLE:
        if pts >= lower:
            resolved = rank_id
    return resolved


def current_rank_state(
    *,
    db_rank: int | None = None,
    db_max_rank: int | None = None,
    db_points: int | None = None,
) -> dict[str, int]:
    raw = os.environ.get("FF_RANK", "").strip()
    if raw:
        try:
            rank = int(raw)
        except ValueError:
            rank = 0
        if not 1 <= rank <= len(RANK_TABLE):
            if raw not in _RANK_WARNED:
                _RANK_WARNED.add(raw)
                logging.warning(
                    "FF_RANK=%r is not a valid rank id (the client has ids 1..%d); using 1 (Bronze I). "
                    "An invalid id is what made the lobby show Heroic.", raw, len(RANK_TABLE),
                )
            rank = 1
        max_rank = rank
        _, _, lower, upper = RANK_TABLE[rank - 1]
        points = lower
    elif db_rank is not None or db_points is not None:
        points = max(RANK_STARTING_POINTS, int(db_points if db_points is not None else RANK_STARTING_POINTS))
        rank = int(db_rank) if db_rank is not None else _rank_for_points(points)
        if not 1 <= rank <= len(RANK_TABLE):
            rank = _rank_for_points(points)
        max_rank = max(rank, min(len(RANK_TABLE), int(db_max_rank if db_max_rank is not None else rank)))
    else:
        rank = 1
        max_rank = 1
        points = RANK_STARTING_POINTS
    _, _, lower, upper = RANK_TABLE[rank - 1]
    raw_points = os.environ.get("FF_RANK_POINTS", "").strip()
    if raw_points:
        try:
            points = min(max(int(raw_points), lower), upper)
        except ValueError:
            logging.warning("FF_RANK_POINTS=%r ignored", raw_points)
    return {"rank": rank, "max_rank": max_rank, "points": points, "season_id": RANK_SEASON_ID}


def build_rank_info_message(
    account_id: int,
    *,
    rank_state: dict[str, int] | None = None,
    include_last_season: bool = False,
) -> bytes:
    state = rank_state or current_rank_state()
    fields = [
        _field_varint(1, account_id),
        _field_varint(2, state["season_id"]),
        _field_varint(3, state["rank"]),
        _field_varint(4, state["max_rank"]),
        _field_varint(5, state["points"]),
        _field_varint(6, 1),
    ]
    if include_last_season:
        last_season = b"".join([_field_varint(1, 0), _field_varint(2, 0), _field_varint(3, 0), _field_varint(4, 0)])
        fields.append(_field_bytes(7, last_season))
    fields.append(_field_varint(8, 0))
    return b"".join(fields)


def build_player_ranking_season_stats_res(account_id: int, stats: dict[str, int]) -> bytes:
    return b"".join(
        [
            _field_varint(1, account_id),
            _field_varint(2, stats["season_id"]),
            _field_varint(3, stats["games_played"]),
            _field_varint(4, stats["max_rank"]),
            _field_varint(5, stats["max_ranking_points"]),
            _field_varint(6, stats["wins"]),
            _field_varint(7, stats["top_10_percent_times"]),
            _field_varint(8, stats["top_50_percent_times"]),
            _field_varint(9, stats["survival_time"]),
            _field_varint(10, stats["moving_distance"]),
            _field_varint(11, stats["kills"]),
            _field_varint(12, stats["damage"]),
            _field_varint(13, stats["one_game_most_kills"]),
            _field_varint(14, stats["one_game_most_damage"]),
            _field_varint(15, stats["head_shot_kills"]),
            _field_varint(16, stats["revivals"]),
        ]
    )


def build_avatar_skill_slots_res(avatar_ids: list[int]) -> bytes:
    infos: list[bytes] = []
    for avatar_id in avatar_ids:
        for slot_id in (1, 2, 3):
            infos.append(
                _field_bytes(
                    1,
                    b"".join(
                        [
                            _field_varint(1, int(avatar_id)),
                            _field_varint(2, slot_id),
                            _field_varint(3, 0),
                            _field_varint(4, 2000 * slot_id),
                        ]
                    ),
                )
            )
    return b"".join(infos)


DEFAULT_LOBBY_SOCIAL = {
    "marquees": [
        {
            "language": "en",
            "order": 1,
            "content": "Welcome to Free Fire 1.25.3! Open Mailbox to claim your 10,000 EXP instant level-up reward!",
            "gos_pos": 0,
            "gos_url": "",
        },
        {
            "language": "en",
            "order": 2,
            "content": "Luck Royale: Diamond Royale, Gold Royale & Pumpkin Royale are live now!",
            "gos_pos": 15,
            "gos_url": "",
        },
        {
            "language": "en",
            "order": 3,
            "content": "Guilds & Daily Events are active! Create or join a Guild and claim event rewards!",
            "gos_pos": 0,
            "gos_url": "",
        },
    ],
    "broadcasts": [
        {"nickname": "{nickname}", "navigation_type": 15, "source": "Luck Royale", "item_id": 700000069, "source_id": 4},
        {"nickname": "ViperX", "navigation_type": 15, "source": "Luck Royale", "item_id": 203000061, "source_id": 5},
        {"nickname": "Reaper99", "navigation_type": 15, "source": "Luck Royale", "item_id": 710000118, "source_id": 6},
        {"nickname": "NovaPro", "navigation_type": 15, "source": "Luck Royale", "item_id": 700000068, "source_id": 4},
        {"nickname": "ShadowFox", "navigation_type": 23, "source": "Drop", "item_id": 203000308, "source_id": 0},
    ],
}
_PREV_DEFAULT_MARQUEE = "Welcome to the local Free Fire server!"


def load_lobby_social(store: "LocalStore") -> dict[str, object]:
    path = store.catalog_path.parent / "lobby-social.json"
    if not path.exists():
        path.write_text(json.dumps(DEFAULT_LOBBY_SOCIAL, indent=2) + "\n", encoding="utf-8")
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
        if not isinstance(data.get("marquees", []), list) or not isinstance(data.get("broadcasts", []), list):
            raise ValueError("marquees and broadcasts must be lists")
        old_m = data.get("marquees", [])
        old_b = data.get("broadcasts", [])
        if (
            len(old_m) <= 1
            and len(old_b) <= 1
            and (not old_m or old_m[0].get("content") == _PREV_DEFAULT_MARQUEE)
        ):
            data = dict(DEFAULT_LOBBY_SOCIAL)
            path.write_text(json.dumps(data, indent=2) + "\n", encoding="utf-8")
        return data
    except (OSError, ValueError) as exc:
        logging.warning("lobby-social.json unreadable (%s); using built-in defaults", exc)
        return dict(DEFAULT_LOBBY_SOCIAL)


def build_scroll_marquee_res(store: "LocalStore", region: str, language: str = "en") -> bytes:
    cfg = load_lobby_social(store)
    now = int(time.time())
    marquees = []
    for order, item in enumerate(cfg.get("marquees", []), 1):
        marquees.append(
            b"".join(
                [
                    _field_bytes(1, str(item.get("language", language or "en"))),
                    _field_varint(2, int(item.get("order", order))),
                    _field_bytes(3, str(item.get("content", ""))),
                    _field_varint(4, int(item.get("start_time", now - 86400))),
                    _field_varint(5, int(item.get("end_time", now + 10 * 365 * 86400))),
                    _field_bytes(6, str(item.get("region", region))),
                    _field_varint(7, int(item.get("gos_pos", 0))),
                    _field_bytes(8, str(item.get("gos_url", ""))),
                    _field_varint(9, 1 if item.get("use_embedded_browser") else 0),
                    _field_bytes(10, str(item.get("sub_go_pos", ""))),
                ]
            )
        )
    return b"".join(_field_bytes(1, m) for m in marquees)


def build_broadcast_list_res(
    store: "LocalStore",
    player_nickname: str = "Player",
    *,
    silence_switch: bool = False,
) -> bytes:
    cfg = load_lobby_social(store)
    now = int(time.time())
    messages = []
    for idx, item in enumerate(cfg.get("broadcasts", [])):
        messages.append(
            b"".join(
                [
                    _field_bytes(1, str(item.get("nickname", "{nickname}")).replace("{nickname}", player_nickname)),
                    _field_varint(2, int(item.get("navigation_type", 0))),
                    _field_bytes(3, str(item.get("source", ""))),
                    _field_varint(4, int(item.get("item_id", 0))),
                    _field_varint(5, int(item.get("time_stamp", now - idx * 15))),
                    _field_varint(6, int(item.get("source_id", 0))),
                ]
            )
        )
    return b"".join(_field_bytes(1, m) for m in messages) + _field_varint(2, 1 if silence_switch else 0)


def build_login_broadcast_res(store: "LocalStore", region: str, player_nickname: str = "Player") -> bytes:
    scroll = build_scroll_marquee_res(store, region)
    broadcast = build_broadcast_list_res(store, player_nickname, silence_switch=False)
    return _field_bytes(1, scroll) + _field_bytes(2, broadcast)


def build_account_info_basic(
    account_id: int,
    nickname: str,
    region: str,
    *,
    banner_id: int = 0,
    head_pic: int = 0,
    level: int = 1,
    exp: int = 0,
    clan_name: str = "",
    rank_state: dict[str, int] | None = None,
) -> bytes:
    rstate = rank_state or current_rank_state()
    fields = [
        _field_varint(1, account_id),
        _field_bytes(3, nickname),
        _field_bytes(5, region),
        _field_varint(6, max(1, int(level))),
        _field_varint(7, max(0, int(exp))),
        _field_varint(11, banner_id),
        _field_varint(12, head_pic),
        _field_varint(14, rstate["rank"]),
        _field_varint(15, rstate["points"]),
        _field_varint(20, rstate["season_id"]),
        _field_varint(23, 1),
    ]
    if clan_name:
        fields.append(_field_bytes(13, clan_name))
    return b"".join(fields)


def build_player_personal_show_res(
    account_id: int,
    nickname: str,
    region: str,
    avatar_id: int,
    *,
    skin_color: int = 0,
    clothes: list[int] | None = None,
    equiped_skills: list[tuple[int, int]] | None = None,
    banner_id: int = 0,
    head_pic: int = 0,
    level: int = 1,
    exp: int = 0,
    clan_name: str = "",
    rank_state: dict[str, int] | None = None,
    clan_basic_info: bytes = b"",
    captain_basic_info: bytes = b"",
) -> bytes:
    basic = build_account_info_basic(
        account_id,
        nickname,
        region,
        banner_id=banner_id,
        head_pic=head_pic,
        level=level,
        exp=exp,
        clan_name=clan_name,
        rank_state=rank_state,
    )
    fields = [
        _field_bytes(1, basic),
        _field_bytes(
            2,
            build_avatar_profile(
                avatar_id,
                skin_color=skin_color,
                clothes=clothes,
                equiped_skills=equiped_skills,
            ),
        ),
    ]
    if clan_basic_info:
        fields.append(_field_bytes(6, clan_basic_info))
    if captain_basic_info:
        fields.append(_field_bytes(7, captain_basic_info))
    return b"".join(fields)


def build_collection_hide_res() -> bytes:
    return _field_varint(1, 0)


def _encode_award_desc(award_id: int, award_num: int, award_type: int = 1) -> bytes:
    return b"".join(
        [
            _field_varint(1, award_type),
            _field_varint(2, award_id),
            _field_varint(3, award_num),
            _field_varint(4, 0),
            _field_varint(5, 0),
            _field_varint(6, 0),
        ]
    )


def build_ranking_season_config_res() -> bytes:
    now = int(time.time())
    season = b"".join(
        [
            _field_varint(1, 1),
            _field_varint(2, now - 30 * 86400),
            _field_varint(3, now + 365 * 86400),
            _field_bytes(4, "Local Season"),
            _field_varint(5, RANK_STARTING_POINTS),
            _field_bytes(6, "1"),
        ]
    )
    tier_rewards: dict[int, tuple[list[tuple[int, int]], list[tuple[int, int]]]] = {
        1: ([(800000001, 200)], [(800000001, 500)]),
        4: ([(800000001, 500)], [(800000001, 1000)]),
        7: ([(800000001, 1000), (203000056, 1)], [(800000001, 1500), (901000001, 1)]),
        11: ([(800000001, 1500), (203000057, 1)], [(800000001, 2000), (902000001, 1)]),
        15: ([(800000001, 2000), (203000058, 1)], [(800000001, 3000)]),
        19: ([(800000001, 5000), (203000061, 1)], [(800000001, 5000), (203000348, 1)]),
    }
    parts = [_field_bytes(1, season)]
    for rank_id, _, _, _ in RANK_TABLE:
        lvl_items, sea_items = tier_rewards.get(rank_id, ([(800000001, 100 * rank_id)], [(800000001, 150 * rank_id)]))
        desc_parts = [_field_varint(1, rank_id)]
        for aid, anum in lvl_items:
            desc_parts.append(_field_bytes(2, _encode_award_desc(aid, anum)))
        for aid, anum in sea_items:
            desc_parts.append(_field_bytes(3, _encode_award_desc(aid, anum)))
        parts.append(_field_bytes(2, b"".join(desc_parts)))
    return b"".join(parts)


def build_player_ranking_info_res(
    account_id: int,
    *,
    rank_state: dict[str, int] | None = None,
    include_last_season: bool = False,
) -> bytes:
    return build_rank_info_message(account_id, rank_state=rank_state, include_last_season=include_last_season)


def build_skill_list_res(account_id: int, skill_ids: list[int] | None = None) -> bytes:
    parts = [_field_varint(1, account_id)]
    for sid in skill_ids or []:
        parts.append(_field_varint(2, int(sid)))
    return b"".join(parts)


def build_login_profile_res(
    account_id: int,
    avatar_id: int,
    avatar_ids: list[int] | None = None,
    *,
    skin_color: int = 0,
    clothes: list[int] | None = None,
    skills_by_avatar: dict[int, list[tuple[int, int]]] | None = None,
    skill_ids: list[int] | None = None,
) -> bytes:
    profile_res = build_profile_list_res(
        avatar_id,
        avatar_ids,
        skin_color=skin_color,
        clothes=clothes,
        skills_by_avatar=skills_by_avatar,
    )
    skill_res = build_skill_list_res(account_id, skill_ids=skill_ids)
    pet_info = b"".join(
        [
            _field_varint(1, 0),
            _field_bytes(2, ""),
            _field_varint(3, 0),
            _field_varint(4, 0),
            _field_varint(5, 0),
        ]
    )
    return b"".join(
        [
            _field_bytes(1, profile_res),
            _field_bytes(2, skill_res),
            _field_bytes(3, pet_info),
        ]
    )


def build_attendance_res() -> bytes:
    now = int(time.time())
    attendance = b"".join(
        [
            _field_varint(2, now + 86400),
            _field_bytes(3, ""),
            _field_bytes(4, ""),
        ]
    )
    children = [b"", attendance, b"", b""]
    return b"".join(_field_bytes(tag, value) for tag, value in enumerate(children, 1))


def build_platform_profile_res(account_id: int, nickname: str) -> bytes:
    return b"".join(
        [
            _field_bytes(1, str(account_id)),
            _field_varint(2, 0),
            _field_bytes(3, nickname),
            _field_bytes(4, b""),
        ]
    )


def build_daily_ranking_reward_res() -> bytes:
    return _field_varint(1, 0)


def _read_varint(buf: bytes, pos: int) -> tuple[int, int]:
    value = shift = 0
    while pos < len(buf) and shift < 70:
        byte = buf[pos]
        pos += 1
        value |= (byte & 0x7F) << shift
        if byte < 0x80:
            return value, pos
        shift += 7
    raise ValueError("truncated varint")


def protobuf_field_numbers(buf: bytes) -> list[int]:
    tags: list[int] = []
    pos = 0
    while pos < len(buf):
        key, pos = _read_varint(buf, pos)
        tag, wire = key >> 3, key & 7
        if tag == 0:
            raise ValueError("invalid protobuf tag 0")
        tags.append(tag)
        if wire == 0:
            _, pos = _read_varint(buf, pos)
        elif wire == 1:
            pos += 8
        elif wire == 2:
            size, pos = _read_varint(buf, pos)
            pos += size
        elif wire == 5:
            pos += 4
        else:
            raise ValueError(f"unsupported protobuf wire type {wire}")
        if pos > len(buf):
            raise ValueError("truncated protobuf field")
    return tags


def protobuf_tag_text(buf: bytes) -> str:
    if not buf:
        return "none"
    try:
        return ",".join(map(str, protobuf_field_numbers(buf)))
    except ValueError:
        return "invalid-protobuf"


def frame(cmd: int, region: int, body: bytes = b"") -> bytes:
    if cmd == 2 and not body:
        return bytes((cmd & 0xFF,))
    return bytes((cmd & 0xFF,)) + struct.pack("!I", len(body)) + body


def server_message_frame(cmd: int, body: bytes = b"", region: int = 0) -> bytes:
    if os.environ.get("FF_TCP_APP_FRAME", "noregion").strip().lower() == "region":
        return bytes((cmd & 0xFF, region & 0xFF)) + struct.pack("!I", len(body)) + body
    return bytes((cmd & 0xFF,)) + struct.pack("!I", len(body)) + body


def recv_exact(sock: socket.socket, size: int) -> bytes | None:
    chunks = bytearray()
    while len(chunks) < size:
        part = sock.recv(size - len(chunks))
        if not part:
            return None
        chunks.extend(part)
    return bytes(chunks)


def build_group_member_info(
    store: LocalStore | None,
    account_id: int,
    region: str,
    fallback_nickname: str = "LocalPlayer",
    *,
    join_time: int = 0,
    ready: bool = False,
    role: int = 1,
) -> bytes:
    if store is not None:
        nick = store.nickname_for(account_id, fallback_nickname)
        prog = store.account_progress(account_id)
        rank_state = current_rank_state(
            db_rank=int(prog["rank"]),
            db_max_rank=int(prog["max_rank"]),
            db_points=int(prog["ranking_points"]),
        )
        prof = normalized_profile_state(store, account_id)
        level = int(prog["level"])
        avatar_id = int(prof["avatar_id"])
        skin_color = int(prof["skin_color"])
        clothes = [int(x) for x in prof["clothes"]]
        banner_id = int(prof["banner_id"])
        head_pic = int(prof["head_pic"])
        shows = [int(x) for x in prof.get("shows", [])]
    else:
        nick = fallback_nickname
        level = 1
        avatar_id = CLIENT_PROFILE_AVATAR_IDS[0]
        rank_state = current_rank_state()
        skin_color = 0
        clothes = []
        banner_id = 0
        head_pic = 0
        shows = []
    return b"".join(
        [
            _field_varint(1, account_id),
            _field_bytes(2, nick),
            _field_bytes(3, region),
            _field_varint(4, join_time or int(time.time())),
            _field_varint(5, level),
            _field_varint(6, avatar_id),
            _field_varint(7, skin_color),
            _pack_uints(8, clothes),
            _field_varint(9, 1 if ready else 0),
            _field_varint(10, rank_state["rank"]),
            _field_varint(11, rank_state["points"]),
            _field_varint(12, banner_id),
            _field_varint(13, head_pic),
            _field_varint(14, role),
            _pack_uints(15, shows),
        ]
    )


def build_group_info(
    store: LocalStore | None,
    account_id: int,
    group_state: dict[str, object],
    fallback_nickname: str = "LocalPlayer",
) -> bytes:
    region_str = str(group_state.get("region", "ASIA"))
    members_map = group_state.get("members")
    if isinstance(members_map, dict) and members_map:
        member_chunks = [
            _field_bytes(
                6,
                build_group_member_info(
                    store,
                    int(mid),
                    region_str,
                    fallback_nickname,
                    join_time=int(minfo.get("join_time", int(time.time()))),
                    ready=(True if int(minfo.get("role", 1 if int(mid) == int(group_state.get("leader_id", account_id)) else 0)) == 1 else bool(minfo.get("ready", False))),
                    role=int(minfo.get("role", 1 if int(mid) == int(group_state.get("leader_id", account_id)) else 0)),
                ),
            )
            for mid, minfo in members_map.items()
        ]
    else:
        member_chunks = [
            _field_bytes(
                6,
                build_group_member_info(
                    store,
                    account_id,
                    region_str,
                    fallback_nickname,
                    join_time=int(group_state.get("join_time", int(time.time()))),
                    ready=True,
                    role=1,
                ),
            )
        ]
    map_ids = [int(m) for m in group_state.get("map_ids", [1])] or [1]
    return b"".join(
        [
            _field_varint(1, int(group_state["group_id"])),
            _field_bytes(2, region_str),
            _field_varint(3, 1 if group_state.get("auto_group") else 0),
            _field_varint(4, int(group_state.get("group_mode", 0))),
            _field_varint(5, 1 if group_state.get("is_ranking_match") else 0),
            *member_chunks,
            _pack_uints(7, map_ids),
            _field_varint(8, int(group_state.get("game_mode", 1))),
        ]
    )


class LobbyTCPHandler(socketserver.BaseRequestHandler):
    def _handle_group_tcp(
        self,
        sock: socket.socket,
        region: int,
        account_id: int,
        app_command: int,
        content: bytes,
    ) -> None:
        store: LocalStore | None = getattr(self.server, "store", None)
        region_str = str(getattr(self.server, "region", "BD"))
        fallback_nick = str(getattr(self.server, "nickname", "LocalPlayer"))
        req = parse_proto_fields(content) if content else {}
        acct = account_id or DEFAULT_ACCOUNT_ID

        def send_group(reply_cmd: int, payload: bytes) -> None:
            notify = build_tcp_message_notify(
                account_id=acct,
                protocol=5,
                command=reply_cmd,
                content=payload,
            )
            sock.sendall(server_message_frame(5, notify, region))

        if app_command == 1:
            is_ranking = bool(_scalar(req, 1, 0))
            map_ids = _packed_uints(req, 2) or [1]
            game_mode = _scalar(req, 3, 1) or 1
            group_mode = _scalar(req, 4, 1)
            if store is not None:
                grp = store.create_group(
                    acct,
                    region_str,
                    is_ranking_match=is_ranking,
                    map_ids=map_ids,
                    game_mode=game_mode,
                    group_mode=group_mode,
                )
            else:
                grp = {
                    "group_id": acct,
                    "region": region_str,
                    "auto_group": False,
                    "group_mode": group_mode,
                    "is_ranking_match": is_ranking,
                    "map_ids": map_ids,
                    "game_mode": game_mode,
                    "join_time": int(time.time()),
                    "ready": False,
                }
            send_group(1, build_group_info(store, acct, grp, fallback_nick))
            logging.info(
                "TCP_GROUP CREATE account=%d group_id=%s group_mode=%d game_mode=%d maps=%s ranked=%s",
                acct,
                grp["group_id"],
                group_mode,
                game_mode,
                map_ids,
                is_ranking,
            )
            return

        def broadcast_group(cmd_id: int, grp_obj: dict[str, object], payload: bytes) -> None:
            members = grp_obj.get("members") or {acct: {}}
            tcp_srv = self.server if isinstance(self.server, ThreadedTCPServer) else None
            for mid in members:
                mid_int = int(mid)
                if mid_int == acct:
                    send_group(cmd_id, payload)
                elif tcp_srv is not None:
                    tcp_srv.push_notify(mid_int, 5, cmd_id, payload)

        if app_command == 2:
            invitee_id = _scalar(req, 1, 0)
            if store is not None and invitee_id > 0:
                grp = store.invite_to_group(acct, invitee_id, region_str)
                inviter_info = build_group_member_info(store, acct, region_str, fallback_nick, role=1)
                map_ids = [int(m) for m in grp.get("map_ids", [1])] or [1]
                invite_ntf = b"".join([
                    _field_varint(1, int(grp["group_id"])),
                    _field_bytes(2, inviter_info),
                    _field_varint(3, 1 if grp.get("is_ranking_match") else 0),
                    _pack_uints(4, map_ids),
                    _field_varint(5, int(grp.get("game_mode", 1))),
                    _field_varint(6, int(grp.get("group_mode", 3))),
                ])
                if isinstance(self.server, ThreadedTCPServer):
                    self.server.push_notify(invitee_id, 5, 3, invite_ntf)
                send_group(2, build_group_info(store, acct, grp, fallback_nick))
                logging.info("TCP_GROUP INVITE inviter=%d invitee=%d group_id=%s", acct, invitee_id, grp["group_id"])
            return

        if app_command == 4:
            gid = _scalar(req, 1, 0)
            grp = store.accept_group_invite(acct, gid) if store is not None else None
            if grp is not None:
                info_bytes = build_group_info(store, acct, grp, fallback_nick)
                broadcast_group(6, grp, info_bytes)
                broadcast_group(14, grp, info_bytes)
                logging.info("TCP_GROUP ACCEPT account=%d group_id=%s members=%s", acct, grp["group_id"], list((grp.get("members") or {}).keys()))
            return

        if app_command == 5:
            if store is not None:
                store.refuse_group_invite(acct)
            send_group(5, b"")
            return

        if app_command == 17:
            auto_group = bool(_scalar(req, 2, 0)) if 2 in req else None
            group_mode = _scalar(req, 3, 0) if 3 in req else None
            game_mode = _scalar(req, 4, 0) if 4 in req else None
            map_ids = _packed_uints(req, 5)
            is_ranking = bool(_scalar(req, 6, 0)) if 6 in req else None
            if store is not None:
                grp = store.change_group(
                    acct,
                    region_str,
                    auto_group=auto_group,
                    group_mode=group_mode,
                    game_mode=game_mode,
                    map_ids=map_ids or None,
                    is_ranking_match=is_ranking,
                )
            else:
                grp = {
                    "group_id": _scalar(req, 1, acct) or acct,
                    "region": region_str,
                    "auto_group": bool(auto_group),
                    "group_mode": group_mode if group_mode is not None else 1,
                    "is_ranking_match": bool(is_ranking),
                    "map_ids": map_ids or [1],
                    "game_mode": game_mode or 1,
                    "join_time": int(time.time()),
                    "ready": False,
                }
            send_group(17, b"")
            broadcast_group(18, grp, build_group_info(store, acct, grp, fallback_nick))
            logging.info(
                "TCP_GROUP CHANGE account=%d group_id=%s group_mode=%s game_mode=%s maps=%s ranked=%s",
                acct,
                grp["group_id"],
                grp["group_mode"],
                grp["game_mode"],
                grp["map_ids"],
                grp["is_ranking_match"],
            )
            return

        if app_command == 7:
            gid = acct
            remaining_grp = None
            if store is not None:
                gid, remaining_grp = store.leave_group(acct)
                gid = gid or acct
            send_group(7, b"")
            if remaining_grp is not None:
                rem_info = build_group_info(store, int(remaining_grp.get("leader_id", gid)), remaining_grp, fallback_nick)
                leave_ntf = _field_varint(1, acct) + _field_varint(2, 0) + _field_bytes(3, rem_info)
                broadcast_group(8, remaining_grp, leave_ntf)
                broadcast_group(14, remaining_grp, rem_info)
            logging.info("TCP_GROUP LEAVE account=%d group_id=%d", acct, gid)
            return

        if app_command == 9:
            grp = store.get_group(acct) if store is not None else None
            if grp is None and store is not None:
                grp = store.create_group(acct, region_str, group_mode=1)
            if grp is not None:
                send_group(9, b"")
                broadcast_group(10, grp, build_group_info(store, acct, grp, fallback_nick))
                tcp_srv = self.server if isinstance(self.server, ThreadedTCPServer) else None
                battle_srv = getattr(tcp_srv, "battle_server", None) if tcp_srv is not None else None
                if tcp_srv is not None and battle_srv is not None:
                    map_ids = [int(m) for m in (grp.get("map_ids") or [1])] or [1]
                    is_ranked = bool(grp.get("is_ranking_match", False))
                    if is_ranked:
                        ranked_pool = [m for m in map_ids if m in (1, 3)]
                        sel_map = random.choice(ranked_pool) if len(ranked_pool) > 1 else random.choice([1, 3])
                    else:
                        sel_map = random.choice(map_ids) if len(map_ids) > 1 else map_ids[0]
                    member_ids = [int(m) for m in (grp.get("members") or {acct: {}}).keys()]
                    if acct not in member_ids:
                        member_ids.insert(0, acct)
                    tcp_srv.enqueue_matchmaking(
                        account_id=acct,
                        member_ids=member_ids,
                        map_id=sel_map,
                        game_mode=int(grp.get("game_mode", 1)),
                        match_mode=(2 if is_ranked else 1),
                        group_mode=int(grp.get("group_mode", 1)),
                        auto_group=bool(grp.get("auto_group", False)),
                        server_addr=self._battle_server_addr(sock),
                    )
            return

        if app_command == 11:
            grp = store.get_group(acct) if store is not None else None
            tcp_srv = self.server if isinstance(self.server, ThreadedTCPServer) else None
            if tcp_srv is not None:
                tcp_srv.cancel_matchmaking_queue(acct)
                battle_srv = getattr(tcp_srv, "battle_server", None)
                if battle_srv is not None:
                    battle_srv.cancel_matchmaking(acct)
            if grp is not None:
                member = build_group_member_info(store, acct, region_str, fallback_nick, ready=bool(grp.get("ready")))
                stop_ntf = _field_bytes(1, member) + _field_bytes(2, build_group_info(store, acct, grp, fallback_nick))
                broadcast_group(12, grp, stop_ntf)
            return

        if app_command == 14:
            grp = store.get_group(acct) if store is not None else None
            if grp is not None:
                send_group(14, build_group_info(store, acct, grp, fallback_nick))
            else:
                send_group(13, _field_varint(1, acct) + _field_varint(2, 0) + _field_varint(3, 0))
            return

        if app_command == 15:
            ready = bool(_scalar(req, 2, 1))
            grp = store.set_group_ready(acct, ready) if store is not None else None
            if grp is not None:
                send_group(17, b"")
            broadcast_group(18, grp, build_group_info(store, acct, grp, fallback_nick))
            return

        logging.warning("TCP_GROUP UNHANDLED command=%d account=%d content_tags=%s", app_command, acct, protobuf_tag_text(content))

    def _detect_lan_udp_host(self) -> str:
        cached = str(getattr(self.server, "_detected_battle_host", "")).strip()
        if cached:
            return cached
        resolved = ""
        try:
            probe = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
            probe.connect(("8.8.8.8", 80))
            resolved = probe.getsockname()[0]
            probe.close()
        except OSError:
            resolved = "127.0.0.1"
        self.server._detected_battle_host = resolved
        logging.info("Resolved LAN UDP battle host -> %s", resolved)
        return resolved

    def _battle_server_addr(self, sock: socket.socket) -> str:
        battle_srv: BattleServer | None = getattr(self.server, "battle_server", None)
        port = battle_srv.port if battle_srv is not None else DEFAULT_BATTLE_PORT
        override = str(getattr(self.server, "battle_host", "") or os.environ.get("FF_BATTLE_HOST", "")).strip()
        if override:
            return f"{override}:{port}"
        try:
            peer_ip = sock.getpeername()[0]
        except OSError:
            peer_ip = ""
        sessions_map = getattr(self.server, "active_sessions", {})
        http_host = str(sessions_map.get(f"host:{peer_ip}") or "").strip()
        try:
            local_ip = sock.getsockname()[0]
        except OSError:
            local_ip = "127.0.0.1"
        if local_ip in ("127.0.0.1", "::1", "0.0.0.0"):
            return f"{self._detect_lan_udp_host()}:{port}"
        if http_host and http_host not in ("127.0.0.1", "localhost", "0.0.0.0"):
            return f"{http_host}:{port}"
        return f"{local_ip}:{port}"

    def _register_client(self, account_id: int, sock: socket.socket, region: int) -> None:
        if isinstance(self.server, ThreadedTCPServer):
            self.server.register_client(account_id, sock, region)

    def handle(self) -> None:
        peer = self.client_address[0]
        logging.info("TCP connected from %s", peer)
        sock: socket.socket = self.request
        sock.settimeout(45)
        registered_aid = DEFAULT_ACCOUNT_ID
        clan_synced_aids: set[int] = set()
        self._register_client(registered_aid, sock, 0)
        try:
            while True:
                prefix = recv_exact(sock, 2)
                if prefix is None:
                    logging.info("TCP peer closed")
                    return
                cmd, region = prefix[0], prefix[1]
                if cmd == 2:
                    size = 0
                    body = b""
                else:
                    length_bytes = recv_exact(sock, 4)
                    if length_bytes is None:
                        logging.warning("TCP truncated frame header cmd=%d region=%d", cmd, region)
                        return
                    size = struct.unpack("!I", length_bytes)[0]
                    if size > MAX_PACKET:
                        little_size = struct.unpack("<I", length_bytes)[0]
                        if little_size > MAX_PACKET:
                            logging.warning("TCP invalid frame header cmd=%d region=%d; closing", cmd, region)
                            return
                        size = little_size
                        logging.warning("TCP frame length looked little-endian; using %d", size)
                    body = recv_exact(sock, size)
                    if body is None:
                        logging.warning("TCP truncated body cmd=%d expected=%d", cmd, size)
                        return
                logging.info("TCP packet cmd=%d region=%d payload_bytes=%d", cmd, region, size)
                if cmd == 1:
                    sock.sendall(frame(1, region))
                    logging.info("TCP sent empty TCP_INIT confirmation")
                    sock.sendall(frame(2, region))
                    logging.info("TCP sent initial TCP_HEARTBEAT; client requires it to confirm the server")
                    logging.info("TCP_INIT acknowledged; waiting for an app-level request")
                elif cmd == 2:
                    sock.sendall(frame(2, region))
                    logging.debug("TCP echoed heartbeat")
                elif cmd in (3, 4, 5, 17):
                    try:
                        fields = parse_proto_fields(body)
                        is_proto_req = (
                            1 in fields
                            and not any(tag in fields for tag in (3, 4, 5))
                            and (2 not in fields or isinstance(fields[2][-1], bytes))
                        )
                        sessions_map = getattr(self.server, "active_sessions", {})
                        resolved_aid = int(sessions_map.get(peer) or sessions_map.get("_latest") or DEFAULT_ACCOUNT_ID)
                        if is_proto_req:
                            app_command = _scalar(fields, 1, -1)
                            content = fields[2][-1] if 2 in fields else b""
                            protocol = cmd
                            ret = 0
                            account_id = resolved_aid
                            envelope_kind = "ProtoReq"
                        else:
                            protocol = _scalar(fields, 2, -1)
                            app_command = _scalar(fields, 4, -1)
                            ret = _scalar(fields, 3, 0)
                            account_id = _scalar(fields, 1, 0) or resolved_aid
                            content_values = fields.get(5, [])
                            content = content_values[-1] if content_values and isinstance(content_values[-1], bytes) else b""
                            envelope_kind = "MessageNotify"
                    except (ValueError, IndexError) as exc:
                        logging.warning("TCP_USER malformed request: %s", exc)
                        continue
                    if account_id != registered_aid:
                        registered_aid = account_id
                    self._register_client(registered_aid, sock, region)

                    if envelope_kind == "ProtoReq":
                        logging.info(
                            "TCP_USER received ProtoReq cmd=%d command=%d inferred_protocol=%d content_bytes=%d content_tags=%s",
                            cmd,
                            app_command,
                            protocol,
                            len(content),
                            protobuf_tag_text(content),
                        )

                    if protocol == 5:
                        try:
                            self._handle_group_tcp(sock, region, account_id, app_command, content)
                        except ValueError as exc:
                            logging.warning("TCP_GROUP malformed request: %s", exc)
                        continue

                    if protocol == 18:
                        try:
                            cfields = parse_proto_fields(content) if content else {}
                        except ValueError:
                            cfields = {}
                        tcp_srv = self.server if isinstance(self.server, ThreadedTCPServer) else None
                        store_chat: LocalStore | None = getattr(self.server, "store", None)
                        if app_command in (3, 4):
                            notify = build_tcp_message_notify(account_id, 18, app_command, b"")
                            sock.sendall(server_message_frame(18, notify, region))
                        elif app_command == 1:
                            ch_id = _scalar(cfields, 2, 0)
                            ch_type = _scalar(cfields, 3, 0)
                            msg_text = _str_field(cfields, 4)
                            grp_id = _scalar(cfields, 6, 0)
                            now_ts = int(time.time())
                            msg_ntf = b"".join([
                                _field_varint(1, account_id),
                                _field_varint(2, ch_id),
                                _field_varint(3, ch_type),
                                _field_bytes(4, msg_text),
                                _field_varint(5, now_ts),
                                _field_varint(6, grp_id),
                            ])
                            targets: set[int] = {account_id}
                            if ch_type == 0 and store_chat is not None:
                                grp = store_chat.get_group(account_id) or store_chat.get_group_by_id(grp_id or ch_id)
                                if grp is not None:
                                    targets.update(int(m) for m in (grp.get("members") or {}).keys())
                            elif ch_type == 2 and ch_id > 0:
                                targets.add(int(ch_id))
                            elif tcp_srv is not None:
                                with tcp_srv._clients_lock:
                                    targets.update(tcp_srv._active_clients.keys())
                            for tid in targets:
                                if tid == account_id:
                                    sock.sendall(server_message_frame(18, build_tcp_message_notify(tid, 18, 2, msg_ntf), region))
                                elif tcp_srv is not None:
                                    tcp_srv.push_notify(tid, 18, 2, msg_ntf)
                        continue

                    if protocol == 15:
                        try:
                            pfields = parse_proto_fields(content) if content else {}
                        except ValueError:
                            pfields = {}
                        req_ids = _packed_uints(pfields, 1)
                        list_type = _scalar(pfields, 2, 0)
                        tcp_srv = self.server if isinstance(self.server, ThreadedTCPServer) else None
                        online_ids = set(tcp_srv._active_clients.keys()) if tcp_srv is not None else {account_id}
                        region_str = str(getattr(self.server, "region", "ASIA"))
                        pchunks = []
                        for pid in req_ids:
                            st = 1 if int(pid) in online_ids else 0
                            pchunks.append(_field_bytes(1, _field_varint(1, int(pid)) + _field_bytes(2, region_str) + _field_varint(3, st)))
                        pres_res = b"".join(pchunks) + _field_varint(2, list_type)
                        sock.sendall(server_message_frame(15, build_tcp_message_notify(account_id, 15, app_command, pres_res), region))
                        continue

                    battle_srv: BattleServer | None = getattr(self.server, "battle_server", None)
                    store: LocalStore | None = getattr(self.server, "store", None)
                    fallback_nick = str(getattr(self.server, "nickname", "LocalPlayer"))

                    if protocol == 3 and app_command == 7:
                        response = build_game_opening_info_res(content)
                        notify = build_tcp_message_notify(
                            account_id=account_id,
                            protocol=protocol,
                            command=app_command,
                            content=response,
                        )
                        framed = server_message_frame(3, notify, region)
                        sock.sendall(framed)
                        logging.info("GAMEOPENINGINFO rows=%s", [(r[0], r[1], r[2]) for r in _opening_rows()])
                        if store is not None and account_id not in clan_synced_aids and isinstance(self.server, ThreadedTCPServer):
                            clan_synced_aids.add(account_id)
                            prog = store.account_progress(account_id)
                            cid = int(prog.get("clan_id", 0))
                            if cid > 0:
                                tcp_srv = self.server

                                def _sync_lobby_clan(aid: int = account_id, clan_id: int = cid) -> None:
                                    clear_payload = _field_varint(1, 0) + _field_varint(2, aid)
                                    set_payload = _field_varint(1, clan_id) + _field_varint(2, aid)
                                    tcp_srv.push_notify(aid, 12, 2, clear_payload)
                                    time.sleep(0.08)
                                    tcp_srv.push_notify(aid, 12, 2, set_payload)

                                threading.Timer(0.35, _sync_lobby_clan).start()
                    elif protocol == 3 and app_command in (1, 3):
                        try:
                            request_fields = parse_proto_fields(content) if content else {}
                        except ValueError as exc:
                            logging.warning("TCP_USER malformed MATCHMAKING.START request: %s", exc)
                            continue
                        if app_command == 1:
                            map_ids = _packed_uints(request_fields, 1) or [1]
                            game_mode = _scalar(request_fields, 2, 1)
                            is_ranking_match = bool(_scalar(request_fields, 3, 0))
                            group_mode = 0
                        else:
                            map_ids = _packed_uints(request_fields, 1) or [1]
                            group_mode = _scalar(request_fields, 3, 1)
                            is_ranking_match = bool(_scalar(request_fields, 5, 0))
                            game_mode = _scalar(request_fields, 6, 1)

                        if is_ranking_match:
                            ranked_pool = [m for m in map_ids if m in (1, 3)]
                            selected_map = random.choice(ranked_pool) if len(ranked_pool) > 1 else random.choice([1, 3])
                        else:
                            selected_map = random.choice(map_ids) if len(map_ids) > 1 else (map_ids[0] if map_ids else 1)
                        match_mode = 2 if is_ranking_match else 1
                        notify = build_tcp_message_notify(
                            account_id=account_id,
                            protocol=protocol,
                            command=app_command,
                            content=b"",
                        )
                        sock.sendall(server_message_frame(3, notify, region))

                        if battle_srv is not None:
                            grp = store.get_group(account_id) if store is not None else None
                            member_ids = [int(m) for m in (grp.get("members") or {account_id: {}}).keys()] if grp is not None else [account_id]
                            if account_id not in member_ids:
                                member_ids.insert(0, account_id)
                            auto_group = bool(grp.get("auto_group", False)) if grp is not None else False
                            eff_group_mode = int(grp.get("group_mode", group_mode)) if grp is not None and group_mode == 0 else group_mode
                            saddr = self._battle_server_addr(sock)
                            tcp_srv = self.server if isinstance(self.server, ThreadedTCPServer) else None
                            if tcp_srv is not None:
                                tcp_srv.enqueue_matchmaking(
                                    account_id=account_id,
                                    member_ids=member_ids,
                                    map_id=selected_map,
                                    game_mode=game_mode,
                                    match_mode=match_mode,
                                    group_mode=eff_group_mode,
                                    auto_group=auto_group,
                                    server_addr=saddr,
                                )
                    elif protocol == 3 and app_command in (2, 4, 6, 9):
                        if isinstance(self.server, ThreadedTCPServer):
                            self.server.cancel_matchmaking_queue(account_id)
                        if battle_srv is not None:
                            battle_srv.cancel_matchmaking(account_id)
                        notify = build_tcp_message_notify(account_id, 3, app_command, b"")
                        sock.sendall(server_message_frame(3, notify, region))
                        logging.info("TCP MATCHMAKING cancel/drop/clear command=%d account=%d", app_command, account_id)
                    elif protocol == 3 and app_command == 8:
                        info = battle_srv.reconnect_info(account_id) if battle_srv else None
                        resp = build_check_ingame_player_res(
                            in_match=bool(info),
                            reconnect_ntf=info["ntf_bytes"] if info else b"",
                        )
                        notify = build_tcp_message_notify(account_id, 3, 8, resp)
                        sock.sendall(server_message_frame(3, notify, region))
                    elif protocol == 17 and app_command == 1:
                        info = battle_srv.reconnect_info(account_id) if battle_srv else None
                        if info:
                            notify = build_tcp_message_notify(account_id, 17, 3, info["ntf_bytes"])
                        else:
                            notify = build_tcp_message_notify(account_id, 17, 1, b"", ret=1)
                        sock.sendall(server_message_frame(17, notify, region))
                    elif protocol == 17 and app_command == 2:
                        if battle_srv is not None:
                            battle_srv.cancel_matchmaking(account_id)
                        notify = build_tcp_message_notify(account_id, 17, 2, b"")
                        sock.sendall(server_message_frame(17, notify, region))
                    else:
                        logging.warning(
                            "TCP_USER UNHANDLED (no reply sent) kind=%s protocol=%d command=%d ret=%d account=%d content_bytes=%d content_tags=%s",
                            envelope_kind,
                            protocol,
                            app_command,
                            ret,
                            account_id,
                            len(content),
                            protobuf_tag_text(content),
                        )
                else:
                    logging.info("TCP reserved/unknown command=%d region=%d payload_bytes=%d", cmd, region, size)
        except (OSError, TimeoutError) as exc:
            logging.info("TCP session ended: %s", exc.__class__.__name__)
        finally:
            if isinstance(self.server, ThreadedTCPServer):
                self.server.unregister_client(registered_aid, sock)


class ThreadedTCPServer(socketserver.ThreadingTCPServer):
    allow_reuse_address = True
    daemon_threads = True

    def __init__(self, server_address: tuple[str, int], RequestHandlerClass: type) -> None:
        self._clients_lock = threading.Lock()
        self._active_clients: dict[int, tuple[socket.socket, int]] = {}
        self._mm_lock = threading.Lock()
        self._mm_queue: list[dict[str, object]] = []
        self.battle_server: BattleServer | None = None
        self.battle_host: str = ""
        self.store: LocalStore | None = None
        self.nickname: str = "LocalPlayer"
        super().__init__(server_address, RequestHandlerClass)
        t = threading.Thread(target=self._mm_loop, name="freefire-mm-queue", daemon=True)
        t.start()

    def enqueue_matchmaking(
        self,
        *,
        account_id: int,
        member_ids: list[int],
        map_id: int,
        game_mode: int,
        match_mode: int,
        group_mode: int,
        auto_group: bool,
        server_addr: str,
    ) -> None:
        wait_s = float(os.environ.get("FF_MATCHMAKING_WAIT_S", "10.0"))
        now = time.monotonic()
        with self._mm_lock:
            self._mm_queue = [
                q for q in self._mm_queue if not (set(q["member_ids"]) & set(member_ids))
            ]
            self._mm_queue.append(
                {
                    "account_id": int(account_id),
                    "member_ids": [int(m) for m in member_ids],
                    "map_id": int(map_id),
                    "game_mode": int(game_mode),
                    "match_mode": int(match_mode),
                    "group_mode": int(group_mode),
                    "auto_group": bool(auto_group),
                    "server_addr": str(server_addr),
                    "ready_at": now + max(0.0, wait_s),
                }
            )
        logging.info(
            "MATCHMAKING QUEUED account=%d members=%s map=%d mode=%d group_mode=%d auto_group=%s wait=%.1fs",
            account_id,
            member_ids,
            map_id,
            game_mode,
            group_mode,
            auto_group,
            wait_s,
        )

    def cancel_matchmaking_queue(self, account_id: int) -> None:
        with self._mm_lock:
            self._mm_queue = [q for q in self._mm_queue if int(account_id) not in q["member_ids"]]

    def _mm_loop(self) -> None:
        while True:
            time.sleep(0.5)
            now = time.monotonic()
            batches: list[list[dict[str, object]]] = []
            with self._mm_lock:
                if not self._mm_queue:
                    continue
                pools: dict[tuple[int, int, int, int], list[dict[str, object]]] = {}
                for q in self._mm_queue:
                    key = (int(q["map_id"]), int(q["game_mode"]), int(q["match_mode"]), int(q["group_mode"]))
                    pools.setdefault(key, []).append(q)
                consumed_ids: set[int] = set()
                for key, entries in pools.items():
                    max_players = 20 if key[1] == 2 else 50
                    total_humans = sum(len(e["member_ids"]) for e in entries)
                    oldest_ready = min(float(e["ready_at"]) for e in entries)
                    if now >= oldest_ready or total_humans >= max_players:
                        batch: list[dict[str, object]] = []
                        running = 0
                        for e in entries:
                            sz = len(e["member_ids"])
                            if running + sz <= max_players or not batch:
                                batch.append(e)
                                running += sz
                                consumed_ids.update(e["member_ids"])
                        if batch:
                            batches.append(batch)
                if consumed_ids:
                    self._mm_queue = [
                        q for q in self._mm_queue if not (set(q["member_ids"]) & consumed_ids)
                    ]
            for batch in batches:
                self._launch_mm_batch(batch)

    def _launch_mm_batch(self, batch: list[dict[str, object]]) -> None:
        battle_srv = getattr(self, "battle_server", None)
        store = getattr(self, "store", None)
        fallback_nick = str(getattr(self, "nickname", "LocalPlayer"))
        if battle_srv is None:
            return
        lead = batch[0]
        group_mode = int(lead["group_mode"])
        max_team_sz = 4 if group_mode >= 3 else (2 if group_mode == 2 else 1)
        teams_ids: list[list[int]] = []
        open_auto_teams: list[list[int]] = []
        for e in batch:
            mids = list(e["member_ids"])
            if e["auto_group"] and max_team_sz > 1:
                placed = False
                for ot in open_auto_teams:
                    if len(ot) + len(mids) <= max_team_sz:
                        ot.extend(mids)
                        placed = True
                        break
                if not placed:
                    nt = list(mids)
                    teams_ids.append(nt)
                    if len(nt) < max_team_sz:
                        open_auto_teams.append(nt)
            else:
                teams_ids.append(mids)
        teams_profiles: list[list[tuple[int, dict]]] = []
        for tid_list in teams_ids:
            tprofs = [
                (
                    mid,
                    store.battle_player_profile(mid, fallback_nick) if store is not None else {"nickname": fallback_nick},
                )
                for mid in tid_list
            ]
            teams_profiles.append(tprofs)
        saddr = str(lead["server_addr"])
        match_info = battle_srv.create_match_for_teams(
            teams_profiles,
            group_id=int(lead["account_id"]),
            map_id=int(lead["map_id"]),
            game_mode=int(lead["game_mode"]),
            match_mode=int(lead["match_mode"]),
            group_mode=group_mode,
            server_addr=saddr,
        )
        for tid_list in teams_ids:
            for mid in tid_list:
                self.push_notify(mid, 3, 5, match_info["ntf_bytes"])
        logging.info(
            "MATCHMAKING LAUNCHED -> %s waiting_id=%d battle_id=%d teams=%s map=%d mode=%d group_mode=%d",
            saddr,
            match_info["match_id"],
            match_info["battle_id"],
            teams_ids,
            int(lead["map_id"]),
            int(lead["game_mode"]),
            group_mode,
        )

    def register_client(self, account_id: int, sock: socket.socket, region: int) -> None:
        with self._clients_lock:
            self._active_clients[account_id] = (sock, region)
        active_sessions = getattr(self, "active_sessions", None)
        if isinstance(active_sessions, dict):
            active_sessions[f"tcp:{account_id}"] = int(account_id)

    def unregister_client(self, account_id: int, sock: socket.socket) -> None:
        with self._clients_lock:
            cur = self._active_clients.get(account_id)
            if cur is not None and cur[0] is sock:
                self._active_clients.pop(account_id, None)
        active_sessions = getattr(self, "active_sessions", None)
        if isinstance(active_sessions, dict):
            active_sessions.pop(f"tcp:{account_id}", None)

    def push_notify(self, account_id: int, protocol: int, command: int, content: bytes) -> bool:
        with self._clients_lock:
            cur = self._active_clients.get(account_id)
        if cur is None:
            return False
        sock, region = cur
        notify = build_tcp_message_notify(
            account_id=account_id,
            protocol=protocol,
            command=command,
            content=content,
        )
        try:
            sock.sendall(server_message_frame(protocol, notify, region))
            return True
        except OSError:
            return False



GACHA_AWARD_ITEM = 1
GACHA_DRAW_SINGLE = 1
GACHA_DRAW_MULTI = 2

_GACHA_SCHEMAS: dict[str, list[tuple[str, str]]] = {
    "ClientChestType": [
        ("chest_id", "u32"), ("priority", "u32"), ("coin_type", "u32"), ("start_time", "str"),
        ("end_time", "str"), ("chest_name", "str"), ("exchange_itemid", "u32"), ("free_type", "u32"),
        ("chest_activity", "u32"), ("chest_model_id", "u32"), ("start_time_stamp", "i64"),
        ("end_time_stamp", "i64"), ("once_price", "u32"), ("ten_price", "u32"),
        ("exchange_once_num", "u32"), ("exchange_ten_num", "u32"), ("color_id", "u32"),
        ("must_drop", "bool"), ("extra_reward", "bool"), ("once_num", "u32"), ("ten_num", "u32"),
        ("limit_start_time", "str"), ("limit_end_time", "str"), ("limit_num_daily_one", "u32"),
        ("limit_price_one", "rep_u32"), ("limit_num_daily_ten", "u32"), ("limit_price_ten", "rep_u32"),
        ("discount_start_time", "str"), ("discount_end_time", "str"), ("discount_price_one", "u32"),
        ("discount_price_ten", "u32"), ("show_model_male", "u32"), ("show_model_female", "u32"),
        ("rare_item_max", "u32"), ("first_reward_max", "u32"), ("second_level_count", "u32"),
        ("third_level_count", "u32"), ("extra_reward_reset_day", "rep_u32"), ("chest_sub_id", "u32"),
        ("first_reward_switch", "bool"), ("chest_model_id2", "u32"), ("drop_probability_switch", "bool"),
        ("open_priority_switch", "bool"), ("chest_model_id3", "u32"), ("type", "enum"),
        ("forge_tab_id", "u32"),
    ],
    "GachaShowItem": [
        ("item_id", "u32"), ("is_show", "bool"), ("repeated_item_id", "u32"), ("repeated_item_num", "u32"),
        ("item_type", "enum"), ("item_num", "u32"), ("reward_level", "u32"), ("turntable_props_type", "u32"),
    ],
    "AwardDesc": [
        ("award_type", "enum"), ("award_id", "u32"), ("award_num", "u32"), ("award_max_num", "u32"),
        ("award_expire_time", "u32"), ("award_level", "u32"),
    ],
    "ExtraRewardDesc": [
        ("chest_id", "u32"), ("icon", "str"), ("cdt_type", "u32"), ("cdt_value", "u32"),
        ("reward_list", "rep_msg"), ("chest_sub_id", "u32"), ("special_reward", "str"),
    ],
    "GachaDesc": [
        ("chest_id", "u32"), ("chest_type", "msg"), ("item_list", "rep_msg"), ("extra_rewards", "rep_msg"),
    ],
    "GetGachaDescRes": [("gacha_desc_list", "rep_msg")],
    "GachaInfo": [
        ("chest_id", "u32"), ("lottery_count_weekly", "u32"), ("exchanged_reward_list", "rep_u32"),
        ("next_free_time", "i64"), ("not_got_num", "u32"), ("limit_purchase_count_one", "u32"),
        ("limit_purchase_count_ten", "u32"), ("first_draw_reward_num", "u32"),
    ],
    "GetGachaInfoRes": [("gacha_info_list", "rep_msg")],
    "ExchangedAward": [
        ("origin_award_type", "enum"), ("origin_award_id", "u32"), ("origin_award_num", "u32"),
        ("dest_award_type", "enum"), ("dest_award_id", "u32"), ("dest_award_num", "u32"),
    ],
    "AccountLotteryRes": [
        ("lottery_goods", "rep_msg"), ("reward_goods", "rep_msg"), ("extra_one_goods", "rep_msg"),
        ("lottery_count_weekly", "u32"), ("next_free_time", "i64"), ("limit_purchase_count_one", "u32"),
        ("limit_purchase_count_ten", "u32"), ("not_got_num", "u32"), ("first_draw_reward_num", "u32"),
        ("exchange_item_num", "i32"), ("has_big_reward", "bool"),
    ],
    "RareProbability": [("rare", "u32"), ("probability", "u32")],
    "GetLotteryProbabilityRes": [("rare_pr", "rep_msg")],
    "AwardData": [("items", "rep_msg"), ("coins", "u32"), ("gems", "u32"), ("exps", "u32")],
    "ExchangeGachaExtraRewardRes": [("award_data", "msg"), ("exchanged_reward_list", "rep_u32")],
    "ChestSpecialExchangeDesc": [
        ("forge_tab_id", "u32"), ("tab_name", "str"), ("item_id", "u32"), ("item_num", "u32"),
        ("sort_id", "u32"), ("added_time", "str"), ("expire_time", "str"), ("limited_purchase_times", "u32"),
        ("language", "str"), ("image_url", "str"), ("is_show", "bool"), ("exchange_items", "rep_msg"),
        ("reward_level", "u32"), ("real_image_url", "str"), ("purchase_times", "u32"),
    ],
    "GetGachaSpecialExchangeDescRes": [("chest_special_exchange_descs", "rep_msg")],
    "ExchangeChangeData": [
        ("trans_id", "u64"), ("add_item_list", "rep_msg"), ("del_item_list", "rep_msg"),
        ("coins_delta", "i32"), ("gems_delta", "i32"), ("gop_gems_delta", "i32"), ("reason", "enum"),
        ("sub_reason", "u32"), ("gop_gems", "u32"), ("gop_total_topup", "u64"), ("gop_total_free", "u64"),
        ("exchangeAward", "rep_msg"), ("check_bundle", "bool"),
    ],
    "DoGachaSpecialExchangeRes": [("data", "msg"), ("purchase_times", "u32")],
}


def _encode_schema(name: str, values: dict[str, object]) -> bytes:
    out: list[bytes] = []
    for tag, (field, kind) in enumerate(_GACHA_SCHEMAS[name], 1):
        if field not in values:
            continue
        value = values[field]
        if kind in ("u32", "i32", "u64", "i64", "enum"):
            out.append(_field_varint(tag, int(value)))
        elif kind == "bool":
            out.append(_field_varint(tag, 1 if value else 0))
        elif kind == "str":
            out.append(_field_bytes(tag, str(value)))
        elif kind == "rep_u32":
            out.extend(_field_varint(tag, int(x)) for x in value)
        elif kind == "msg":
            out.append(_field_bytes(tag, value))
        elif kind == "rep_msg":
            out.extend(_field_bytes(tag, x) for x in value)
        else:
            raise ValueError(f"unknown schema kind {kind}")
    return b"".join(out)


def _decode_schema(name: str, buf: bytes) -> dict[str, object]:
    fields = parse_proto_fields(buf)
    out: dict[str, object] = {}
    for tag, (field, kind) in enumerate(_GACHA_SCHEMAS[name], 1):
        if tag in fields:
            out[field] = fields[tag] if kind.startswith("rep") else fields[tag][-1]
    return out


class GachaError(Exception):

    def __init__(self, key: str):
        super().__init__(key)
        self.key = key


def _gacha_ts(text: str) -> int:
    return int(time.mktime(time.strptime(text, "%Y-%m-%d %H:%M:%S")))


def _gacha_period_start(now: float, reset_day: int, hour: int = 4) -> int:
    current = datetime.datetime.fromtimestamp(now)
    anchor = current.replace(hour=hour, minute=0, second=0, microsecond=0)
    start = anchor - datetime.timedelta(days=(current.isoweekday() - reset_day) % 7)
    if start > current:
        start -= datetime.timedelta(days=7)
    return int(start.timestamp())


def _gacha_next_daily_reset(now: float, hour: int = 4) -> int:
    current = datetime.datetime.fromtimestamp(now)
    target = current.replace(hour=hour, minute=0, second=0, microsecond=0)
    if target <= current:
        target += datetime.timedelta(days=1)
    return int(target.timestamp())


def _luck_royale_default_config() -> dict[str, object]:
    pool_rows = {
        "8": [
            (700000069, 7, 5, 0.25, 1), (700000068, 7, 5, 0.25, 1), (700000067, 7, 5, 0.25, 1), (700000066, 7, 5, 0.25, 1),
            (700000003, 7, 4, 20, 0), (700000004, 7, 4, 20, 0), (700000005, 7, 4, 20, 0), (700000006, 7, 4, 20, 0),
            (203000056, 2, 4, 100, 0), (203000057, 2, 4, 100, 0), (203000058, 2, 4, 100, 0), (203000059, 2, 4, 100, 0),
        ],
        "10": [
            (203000061, 2, 4, 3, 1), (203000062, 2, 4, 3, 1), (203000063, 2, 4, 3, 1), (203000064, 2, 4, 3, 1),
            (203000033, 2, 3, 100, 0), (203000039, 2, 3, 100, 0), (203000040, 2, 3, 100, 0),
            (203000041, 2, 3, 100, 0), (203000042, 2, 3, 100, 0), (203000043, 2, 3, 100, 0),
        ],
        "11": [
            (710000118, 7, 5, 1, 1), (710000119, 7, 5, 1, 1),
            (203000308, 2, 5, 30, 0), (203000317, 2, 5, 30, 0), (204000174, 2, 5, 30, 0), (204000182, 2, 5, 30, 0),
            (203000306, 2, 4, 100, 0), (204000172, 2, 4, 100, 0), (205000141, 2, 4, 100, 0),
            (211000121, 2, 4, 100, 0), (211000136, 2, 4, 100, 0), (211000011, 2, 4, 100, 0),
        ],
    }
    tokens = {"8": (802000001, 5, 2, 1), "10": (802000000, 5, 2, 1), "11": (800000304, 20, 5, 2)}
    pools: dict[str, list[dict[str, object]]] = {}
    for pool_id, rows in pool_rows.items():
        token_id, n_rare, n_mid, n_common = tokens[pool_id]
        pools[pool_id] = [
            {
                "item_id": item_id, "item_type": item_type, "item_sub_type": 0, "rarity": rarity,
                "item_num": 1, "weight_single": weight, "weight_ten": weight, "weight_extra": weight,
                "rare": bool(is_rare), "must_drop": False, "show": True, "unique": True,
                "repeat_item_id": token_id, "repeat_item_type": 8,
                "repeat_item_num": n_rare if is_rare else (n_mid if weight <= 30 else n_common),
            }
            for item_id, item_type, rarity, weight, is_rare in rows
        ]

    def chest(**kw: object) -> dict[str, object]:
        base: dict[str, object] = {
            "chest_sub_id": 4, "start_time": "2018-08-13 00:00:00", "end_time": "2099-12-31 23:59:59",
            "first_reward_switch": 0, "first_reward_min": 0, "first_reward_max": 0,
            "second_level_count": 40, "third_level_count": 90, "extra_reward_switch": 0,
            "extra_reward_reset_day": [1], "must_drop": False, "rare_item_min": 0,
            "show_model_male": 102000008, "show_model_female": 101000008, "chest_model_id3": 0,
            "chest_activity": 0, "forge_tab_id": 0, "free_type": 0, "open_priority_switch": 0,
        }
        base.update(kw)
        return base

    chests = [
        chest(
            chest_id=4, type=1, color_id=1, priority=100, chest_name="TXT_CHEST_NAME_GEM", jackpot=8,
            first_reward_switch=1, first_reward_min=1, first_reward_max=3, extra_reward_switch=1,
            rare_item_max=150, chest_model_id=700000069, chest_model_id2=908000002, chest_model_id3=906000008,
            drop_probability_switch=1,
            coin_type=2, once_price=10, ten_price=90, exchange_itemid=802000001, exchange_once_num=1,
            exchange_ten_num=10,
            extra_rewards=[
                {"cond": 5, "items": [[203000056, 1]]}, {"cond": 15, "items": [[203000057, 1]]},
                {"cond": 35, "items": [[203000058, 1]]}, {"cond": 65, "items": [[203000056, 1], [203000057, 1]]},
                {"cond": 125, "items": [[203000056, 1], [203000057, 1], [203000058, 1]]},
            ],
        ),
        chest(
            chest_id=5, type=0, color_id=2, priority=50, chest_name="TXT_CHEST_NAME_GOLD", jackpot=10,
            open_priority_switch=1, rare_item_max=300, chest_model_id=700000069, chest_model_id2=0,
            chest_model_id3=904000005, drop_probability_switch=1,
            coin_type=1, once_price=1000, ten_price=9000, exchange_itemid=802000000, exchange_once_num=1,
            exchange_ten_num=10, free_type=1,
            extra_rewards=[
                {"cond": 5, "items": [[203000033, 1]]}, {"cond": 15, "items": [[203000039, 1]]},
                {"cond": 35, "items": [[203000040, 1]]}, {"cond": 65, "items": [[203000033, 1], [203000039, 1]]},
                {"cond": 125, "items": [[203000033, 1], [203000039, 1], [203000040, 1]]},
            ],
        ),
        chest(
            chest_id=6, type=1, color_id=3, priority=1, start_time="2018-09-05 06:11:59",
            chest_name="TXT_OB11_ZJS_CHEST_NAME_HALLOWEEN", jackpot=11, extra_reward_switch=1,
            rare_item_min=20, rare_item_max=200, chest_model_id=710000118, chest_model_id2=710000119,
            drop_probability_switch=1, chest_activity=1, forge_tab_id=1,
            coin_type=2, once_price=10, ten_price=90, exchange_itemid=800000304, exchange_once_num=1,
            exchange_ten_num=10,
            extra_rewards=[
                {"cond": 5, "items": [[203000306, 1]]}, {"cond": 15, "items": [[204000172, 1]]},
                {"cond": 35, "items": [[205000141, 1]]}, {"cond": 65, "items": [[203000306, 1], [204000172, 1]]},
                {"cond": 125, "items": [[203000306, 1], [204000172, 1], [205000141, 1]]},
            ],
        ),
    ]
    forge = [
        {"forge_tab_id": 1, "tab_name": "TXT_OB11_ZJS_CHEST_NAME_HALLOWEEN", "item_id": item_id,
         "item_type": 2 if item_id < 700000000 else 7, "item_num": 1, "cost_item_id": 800000304,
         "cost_num": cost, "limit": 0, "sort_id": sort_id, "reward_level": 5}
        for sort_id, (item_id, cost) in enumerate(
            [(203000308, 30), (203000317, 30), (204000174, 20), (204000182, 20), (710000118, 100), (710000119, 100)], 1
        )
    ]
    return {
        "_comment": (
            "Luck Royale config. Chest structure/rules come from the client's ChestType table; prices, pools, "
            "weights and conversion amounts are this server's own design - edit freely and restart."
        ),
        "pity": {"tier2_multiplier": 3, "tier3_multiplier": 10, "first_reward_rare_multiplier": 20},
        "probability_scale": 10000,
        "daily_reset_hour": 4,
        "chests": chests,
        "pools": pools,
        "forge": forge,
    }


class LuckRoyale:

    def __init__(self, store: "LocalStore"):
        self.store = store
        self.path = store.catalog_path.parent / "luck-royale.json"
        if not self.path.exists():
            self.path.write_text(json.dumps(_luck_royale_default_config(), indent=2) + "\n", encoding="utf-8")
        self.cfg = json.loads(self.path.read_text(encoding="utf-8"))
        self.chests = {int(c["chest_id"]): c for c in self.cfg["chests"]}
        self.pools = self.cfg["pools"]
        self.forge = self.cfg.get("forge", [])
        self.pity = self.cfg.get("pity", {})
        self._validate()
        with store._connect() as db:
            db.execute(
                """CREATE TABLE IF NOT EXISTS gacha_state (
                    account_id INTEGER NOT NULL,
                    chest_id INTEGER NOT NULL,
                    period_start INTEGER NOT NULL DEFAULT 0,
                    lottery_count_weekly INTEGER NOT NULL DEFAULT 0,
                    exchanged_json TEXT NOT NULL DEFAULT '[]',
                    next_free_time INTEGER NOT NULL DEFAULT 0,
                    not_got_num INTEGER NOT NULL DEFAULT 0,
                    first_draw_reward_num INTEGER NOT NULL DEFAULT 0,
                    PRIMARY KEY (account_id, chest_id)
                )"""
            )
            db.execute(
                """CREATE TABLE IF NOT EXISTS gacha_forge (
                    account_id INTEGER NOT NULL,
                    forge_tab_id INTEGER NOT NULL,
                    item_id INTEGER NOT NULL,
                    times INTEGER NOT NULL DEFAULT 0,
                    PRIMARY KEY (account_id, forge_tab_id, item_id)
                )"""
            )
        logging.info(
            "Luck Royale: chests=%s config=%s",
            {cid: (c["chest_name"], len(self.pools[str(c["jackpot"])])) for cid, c in self.chests.items()},
            self.path,
        )
        logging.info("Luck Royale self-check OK: %s", self.self_check())

    def self_check(self) -> str:
        now = time.time()
        problems: list[str] = []
        active = [c for c in self.chests.values() if self._active(c, now)]
        for chest in self.chests.values():
            if chest not in active:
                logging.warning(
                    "Luck Royale chest %s is HIDDEN: outside its start_time/end_time (%s .. %s)",
                    chest["chest_id"], chest["start_time"], chest["end_time"],
                )
        if not active:
            raise ValueError(
                "Luck Royale self-check FAILED:\n  - no chest is active right now (check start_time/end_time in "
                f"{self.path}); the Luck Royale screen would be blank"
            )
        desc = _decode_schema("GetGachaDescRes", self.desc_response())
        entries = [_decode_schema("GachaDesc", x) for x in desc.get("gacha_desc_list", [])]
        if len(entries) != len(active):
            problems.append(f"GetGachaDesc has {len(entries)} chests, expected {len(active)}")
        total_items = 0
        for entry in entries:
            cid = entry.get("chest_id")
            chest_msg = _decode_schema("ClientChestType", entry.get("chest_type", b""))
            items = [_decode_schema("GachaShowItem", x) for x in entry.get("item_list", [])]
            extras = entry.get("extra_rewards", [])
            total_items += len(items)
            if chest_msg.get("chest_id") != cid:
                problems.append(f"chest {cid}: ClientChestType.chest_id mismatch")
            if not chest_msg.get("chest_name"):
                problems.append(f"chest {cid}: empty chest_name")
            if chest_msg.get("coin_type") not in (1, 2):
                problems.append(f"chest {cid}: coin_type must be 1 or 2")
            if not (chest_msg.get("once_price") and chest_msg.get("ten_price")):
                problems.append(f"chest {cid}: price is 0")
            start_ts, end_ts = int(chest_msg.get("start_time_stamp", 0)), int(chest_msg.get("end_time_stamp", 0))
            if not (start_ts <= now <= end_ts):
                problems.append(f"chest {cid}: not inside its start/end time stamps")
            if not items or any(not it.get("item_id") for it in items):
                problems.append(f"chest {cid}: empty prize list or item_id 0")
            if not any(it.get("is_show") for it in items):
                problems.append(f"chest {cid}: no prize has is_show=true (screen would show nothing)")
            if not extras:
                problems.append(f"chest {cid}: no cumulative extra rewards")
        for chest in active:
            fake_state = {
                "chest_id": chest["chest_id"], "lottery_count_weekly": 0, "exchanged": [], "next_free_time": 0,
                "not_got_num": 0, "first_draw_reward_num": 0,
            }
            info = _decode_schema("GachaInfo", self._info_message(chest, fake_state))
            if info.get("chest_id") != chest["chest_id"]:
                problems.append(f"chest {chest['chest_id']}: GachaInfo chest_id mismatch")
            if chest.get("drop_probability_switch"):
                prob = _decode_schema("GetLotteryProbabilityRes", self.probability_response(int(chest["chest_id"])))
                values = [_decode_schema("RareProbability", x)["probability"] for x in prob.get("rare_pr", [])]
                if not values or abs(sum(int(v) for v in values) - int(self.cfg.get("probability_scale", 10000))) > len(values) + 2:
                    problems.append(f"chest {chest['chest_id']}: probability table empty or does not add up")
            if int(chest.get("forge_tab_id", 0)) and not any(
                int(e["forge_tab_id"]) == int(chest["forge_tab_id"]) for e in self.forge
            ):
                problems.append(f"chest {chest['chest_id']}: forge_tab_id {chest['forge_tab_id']} has no forge entries")
            state = {"not_got_num": 0, "first_draw_reward_num": 0}
            for key in ("weight_single", "weight_ten", "weight_extra"):
                try:
                    self._pick(chest, self.pools[str(chest["jackpot"])], key, state)
                except GachaError as exc:
                    problems.append(f"chest {chest['chest_id']}: cannot draw with {key} ({exc.key})")
        forge = _decode_schema("GetGachaSpecialExchangeDescRes", self.special_exchange_desc_response(0))
        if self.forge and len(forge.get("chest_special_exchange_descs", [])) != len(self.forge):
            problems.append("GetGachaSpecialExchangeDesc entry count mismatch")
        if problems:
            raise ValueError("Luck Royale self-check FAILED:\n  - " + "\n  - ".join(problems))
        return f"{len(entries)} chests, {total_items} prizes, forge entries={len(self.forge)}"

    def _validate(self) -> None:
        for chest_id, chest in self.chests.items():
            rows = self.pools.get(str(chest["jackpot"]))
            if not rows:
                raise ValueError(f"luck-royale.json: chest {chest_id} points at empty/missing pool {chest['jackpot']}")
            for row in rows:
                for key in ("weight_single", "weight_ten", "weight_extra"):
                    if row[key] < 0:
                        raise ValueError(f"luck-royale.json: negative weight in pool {chest['jackpot']}")
            if not any(r["weight_single"] > 0 for r in rows) or not any(r["weight_ten"] > 0 for r in rows):
                raise ValueError(f"luck-royale.json: pool {chest['jackpot']} has no positive weights")
            if chest.get("coin_type") not in (1, 2):
                raise ValueError(f"luck-royale.json: chest {chest_id} coin_type must be 1 (coins) or 2 (gems)")

    def _active(self, chest: dict[str, object], now: float) -> bool:
        return _gacha_ts(str(chest["start_time"])) <= now <= _gacha_ts(str(chest["end_time"]))

    def _chest(self, chest_id: int, now: float) -> dict[str, object]:
        chest = self.chests.get(chest_id)
        if chest is None or not self._active(chest, now):
            raise GachaError("BR_LOTTERY_ID_NOT_FOUND")
        return chest

    def _chest_message(self, chest: dict[str, object]) -> bytes:
        values: dict[str, object] = {
            "chest_id": chest["chest_id"], "priority": chest["priority"], "coin_type": chest["coin_type"],
            "start_time": chest["start_time"], "end_time": chest["end_time"], "chest_name": chest["chest_name"],
            "exchange_itemid": chest["exchange_itemid"], "free_type": chest.get("free_type", 0),
            "chest_activity": chest.get("chest_activity", 0), "chest_model_id": chest["chest_model_id"],
            "start_time_stamp": _gacha_ts(str(chest["start_time"])),
            "end_time_stamp": _gacha_ts(str(chest["end_time"])),
            "once_price": chest["once_price"], "ten_price": chest["ten_price"],
            "exchange_once_num": chest["exchange_once_num"], "exchange_ten_num": chest["exchange_ten_num"],
            "color_id": chest["color_id"], "must_drop": bool(chest.get("must_drop")),
            "extra_reward": bool(chest.get("extra_reward_switch")), "once_num": 1, "ten_num": 10,
            "limit_start_time": "", "limit_end_time": "", "limit_num_daily_one": 0, "limit_price_one": [],
            "limit_num_daily_ten": 0, "limit_price_ten": [], "discount_start_time": "", "discount_end_time": "",
            "discount_price_one": 0, "discount_price_ten": 0,
            "show_model_male": chest.get("show_model_male", 0), "show_model_female": chest.get("show_model_female", 0),
            "rare_item_max": chest.get("rare_item_max", 0), "first_reward_max": chest.get("first_reward_max", 0),
            "second_level_count": chest.get("second_level_count", 0),
            "third_level_count": chest.get("third_level_count", 0),
            "extra_reward_reset_day": chest.get("extra_reward_reset_day", [1]),
            "chest_sub_id": chest["chest_sub_id"], "first_reward_switch": bool(chest.get("first_reward_switch")),
            "chest_model_id2": chest.get("chest_model_id2", 0),
            "drop_probability_switch": bool(chest.get("drop_probability_switch")),
            "open_priority_switch": bool(chest.get("open_priority_switch")),
            "chest_model_id3": chest.get("chest_model_id3", 0), "type": chest.get("type", 0),
            "forge_tab_id": chest.get("forge_tab_id", 0),
        }
        return _encode_schema("ClientChestType", values)

    def _show_item(self, row: dict[str, object]) -> bytes:
        return _encode_schema(
            "GachaShowItem",
            {
                "item_id": row["item_id"], "is_show": bool(row.get("show", True)),
                "repeated_item_id": row.get("repeat_item_id", 0), "repeated_item_num": row.get("repeat_item_num", 0),
                "item_type": GACHA_AWARD_ITEM, "item_num": row.get("item_num", 1),
                "reward_level": row.get("rarity", 0), "turntable_props_type": 0,
            },
        )

    def _award_desc(self, item_id: int, num: int, level: int = 0) -> bytes:
        return _encode_schema(
            "AwardDesc",
            {"award_type": GACHA_AWARD_ITEM, "award_id": item_id, "award_num": num, "award_max_num": 0,
             "award_expire_time": 0, "award_level": level},
        )

    def desc_response(self) -> bytes:
        now = time.time()
        descs = []
        for chest in sorted(self.chests.values(), key=lambda c: -int(c["priority"])):
            if not self._active(chest, now):
                continue
            extra = [
                _encode_schema(
                    "ExtraRewardDesc",
                    {
                        "chest_id": chest["chest_id"], "icon": "", "cdt_type": 1, "cdt_value": reward["cond"],
                        "reward_list": [self._award_desc(i, n) for i, n in reward["items"]],
                        "chest_sub_id": chest["chest_sub_id"], "special_reward": "",
                    },
                )
                for reward in chest.get("extra_rewards", [])
            ]
            items = [self._show_item(row) for row in self.pools[str(chest["jackpot"])]]
            descs.append(
                _encode_schema(
                    "GachaDesc",
                    {
                        "chest_id": chest["chest_id"], "chest_type": self._chest_message(chest),
                        "item_list": items, "extra_rewards": extra,
                    },
                )
            )
        if not descs:
            raise GachaError("BR_LOTTERY_ID_NOT_FOUND")
        return _encode_schema("GetGachaDescRes", {"gacha_desc_list": descs})

    def _state(self, db: sqlite3.Connection, account_id: int, chest: dict[str, object], now: float) -> dict[str, object]:
        chest_id = int(chest["chest_id"])
        reset_day = int((chest.get("extra_reward_reset_day") or [1])[0])
        period = _gacha_period_start(now, reset_day, int(self.cfg.get("daily_reset_hour", 4)))
        row = db.execute(
            "SELECT * FROM gacha_state WHERE account_id=? AND chest_id=?", (account_id, chest_id)
        ).fetchone()
        if row is None:
            first = 0
            if chest.get("first_reward_switch"):
                lo = int(chest.get("first_reward_min", 1) or 1)
                hi = max(lo, int(chest.get("first_reward_max", lo) or lo))
                first = random.randint(lo, hi)
            db.execute(
                """INSERT INTO gacha_state(account_id,chest_id,period_start,first_draw_reward_num)
                   VALUES (?,?,?,?)""",
                (account_id, chest_id, period, first),
            )
        elif int(row["period_start"]) != period:
            db.execute(
                """UPDATE gacha_state SET period_start=?, lottery_count_weekly=0, exchanged_json='[]'
                   WHERE account_id=? AND chest_id=?""",
                (period, account_id, chest_id),
            )
        state = dict(
            db.execute("SELECT * FROM gacha_state WHERE account_id=? AND chest_id=?", (account_id, chest_id)).fetchone()
        )
        state["exchanged"] = [int(x) for x in json.loads(state["exchanged_json"])]
        return state

    def _info_message(self, chest: dict[str, object], state: dict[str, object]) -> bytes:
        return _encode_schema(
            "GachaInfo",
            {
                "chest_id": chest["chest_id"], "lottery_count_weekly": state["lottery_count_weekly"],
                "exchanged_reward_list": state["exchanged"], "next_free_time": state["next_free_time"],
                "not_got_num": state["not_got_num"], "limit_purchase_count_one": 0,
                "limit_purchase_count_ten": 0, "first_draw_reward_num": state["first_draw_reward_num"],
            },
        )

    def info_response(self, account_id: int) -> bytes:
        now = time.time()
        infos = []
        with self.store.lock, self.store._connect() as db:
            db.execute("BEGIN IMMEDIATE")
            self.store._ensure_account(db, account_id)
            for chest in sorted(self.chests.values(), key=lambda c: -int(c["priority"])):
                if self._active(chest, now):
                    infos.append(self._info_message(chest, self._state(db, account_id, chest, now)))
        return _encode_schema("GetGachaInfoRes", {"gacha_info_list": infos})

    def probability_response(self, chest_id: int) -> bytes:
        chest = self._chest(chest_id, time.time())
        if not chest.get("drop_probability_switch"):
            raise GachaError("BR_LOTTERY_HIDE_LOTTERY_PROBABILITY")
        rows = self.pools[str(chest["jackpot"])]
        total = sum(float(r["weight_single"]) for r in rows)
        if total <= 0:
            raise GachaError("BR_LOTTERY_INVALID_TOTAL_WEIGHT")
        by_rarity: dict[int, float] = {}
        for row in rows:
            by_rarity[int(row["rarity"])] = by_rarity.get(int(row["rarity"]), 0.0) + float(row["weight_single"])
        scale = int(self.cfg.get("probability_scale", 10000))
        entries = [
            _encode_schema("RareProbability", {"rare": rarity, "probability": round(weight / total * scale)})
            for rarity, weight in sorted(by_rarity.items(), reverse=True)
        ]
        return _encode_schema("GetLotteryProbabilityRes", {"rare_pr": entries})

    def _pick(
        self, chest: dict[str, object], rows: list[dict[str, object]], weight_key: str, state: dict[str, object],
        *, only_must_drop: bool = False,
    ) -> dict[str, object]:
        pity = self.pity
        not_got = int(state["not_got_num"])
        rare_max = int(chest.get("rare_item_max") or 0)
        rare_min = int(chest.get("rare_item_min") or 0)
        mode, multiplier = "weighted", 1.0
        if only_must_drop:
            mode = "must_drop"
        elif rare_max and not_got + 1 >= rare_max:
            mode = "rare"
        elif rare_min and not_got + 1 < rare_min:
            mode = "no_rare"
        else:
            third = int(chest.get("third_level_count") or 0)
            second = int(chest.get("second_level_count") or 0)
            if third and not_got >= third:
                multiplier = float(pity.get("tier3_multiplier", 10))
            elif second and not_got >= second:
                multiplier = float(pity.get("tier2_multiplier", 3))
            if int(state["first_draw_reward_num"]) > 0:
                multiplier = max(multiplier, float(pity.get("first_reward_rare_multiplier", 20)))

        def candidates(selected_mode: str) -> list[tuple[dict[str, object], float]]:
            result = []
            for row in rows:
                if selected_mode == "rare" and not row["rare"]:
                    continue
                if selected_mode == "no_rare" and row["rare"]:
                    continue
                if selected_mode == "must_drop" and not row.get("must_drop"):
                    continue
                weight = float(row[weight_key]) * (multiplier if row["rare"] else 1.0)
                if weight > 0:
                    result.append((row, weight))
            return result

        pool = candidates(mode) or candidates("weighted")
        if not pool:
            raise GachaError("BR_LOTTERY_INVALID_TOTAL_WEIGHT")
        picked = random.choices([r for r, _ in pool], weights=[w for _, w in pool], k=1)[0]
        return picked

    def _roll(
        self, chest: dict[str, object], rows: list[dict[str, object]], weight_key: str, state: dict[str, object],
    ) -> dict[str, object]:
        picked = self._pick(chest, rows, weight_key, state)
        state["not_got_num"] = 0 if picked["rare"] else int(state["not_got_num"]) + 1
        if int(state["first_draw_reward_num"]) > 0:
            state["first_draw_reward_num"] = int(state["first_draw_reward_num"]) - 1
        return picked

    def _grant(self, db: sqlite3.Connection, account_id: int, item_id: int, num: int, item_type: int, sub_type: int) -> None:
        db.execute(
            """INSERT INTO inventory(account_id,item_id,cnt,item_type,item_sub_type)
               VALUES(?,?,?,?,?)
               ON CONFLICT(account_id,item_id) DO UPDATE SET cnt=cnt+excluded.cnt""",
            (account_id, item_id, num, item_type, sub_type),
        )

    def _owned(self, db: sqlite3.Connection, account_id: int, item_id: int) -> int:
        row = db.execute(
            "SELECT cnt FROM inventory WHERE account_id=? AND item_id=?", (account_id, item_id)
        ).fetchone()
        return int(row[0]) if row else 0

    def _deliver(
        self, db: sqlite3.Connection, account_id: int, row: dict[str, object], owned_now: set[int],
    ) -> bytes:
        item_id = int(row["item_id"])
        num = int(row.get("item_num", 1))
        item_type = int(row.get("item_type", 0))
        sub_type = int(row.get("item_sub_type", 0))
        is_duplicate = bool(row.get("unique", True)) and (item_id in owned_now or self._owned(db, account_id, item_id) > 0)
        dest_id, dest_num = item_id, num
        if is_duplicate and row.get("repeat_item_id"):
            dest_id, dest_num = int(row["repeat_item_id"]), int(row.get("repeat_item_num", 1))
            self._grant(db, account_id, dest_id, dest_num, int(row.get("repeat_item_type", 8)), 0)
        else:
            self._grant(db, account_id, item_id, num, item_type, sub_type)
        owned_now.add(item_id)
        return _encode_schema(
            "ExchangedAward",
            {
                "origin_award_type": GACHA_AWARD_ITEM, "origin_award_id": item_id, "origin_award_num": num,
                "dest_award_type": GACHA_AWARD_ITEM, "dest_award_id": dest_id, "dest_award_num": dest_num,
            },
        )

    def purchase(self, account_id: int, chest_id: int, gacha_type: int, chest_sub_id: int = 0) -> bytes:
        now = time.time()
        chest = self._chest(chest_id, now)
        if gacha_type not in (GACHA_DRAW_SINGLE, GACHA_DRAW_MULTI):
            raise GachaError("BR_LOTTERY_INVALID_LOTTERY_TYPE")
        rows = self.pools[str(chest["jackpot"])]
        single = gacha_type == GACHA_DRAW_SINGLE
        weight_key = "weight_single" if single else "weight_ten"
        count = 1 if single else 10
        with self.store.lock, self.store._connect() as db:
            db.execute("BEGIN IMMEDIATE")
            wallet = self.store._ensure_account(db, account_id)
            state = self._state(db, account_id, chest, now)

            ticket_id = int(chest.get("exchange_itemid") or 0)
            ticket_need = int(chest["exchange_once_num"] if single else chest["exchange_ten_num"])
            cost_gems = 0
            if single and chest.get("free_type") and now >= int(state["next_free_time"]):
                state["next_free_time"] = _gacha_next_daily_reset(now, int(self.cfg.get("daily_reset_hour", 4)))
                consume = "free"
            elif ticket_id and ticket_need and self._owned(db, account_id, ticket_id) >= ticket_need:
                db.execute(
                    "UPDATE inventory SET cnt=cnt-? WHERE account_id=? AND item_id=?",
                    (ticket_need, account_id, ticket_id),
                )
                consume = "voucher"
            else:
                price = int(chest["once_price"] if single else chest["ten_price"])
                column = "coins" if int(chest["coin_type"]) == 1 else "gems"
                if int(wallet[column]) < price:
                    raise GachaError("INSUFFICIENT_FUNDS")
                db.execute(f"UPDATE wallet SET {column}={column}-? WHERE account_id=?", (price, account_id))
                cost_gems = price if column == "gems" else 0
                consume = "money"

            owned_now: set[int] = set()
            picked = [self._roll(chest, rows, weight_key, state) for _ in range(count)]
            if not single and chest.get("must_drop") and not any(r.get("must_drop") for r in picked):
                forced = self._pick(chest, rows, weight_key, state, only_must_drop=True)
                replace_at = next((i for i in range(count - 1, -1, -1) if not picked[i]["rare"]), count - 1)
                picked[replace_at] = forced
            bonus = None
            if not single and chest.get("extra_reward_switch"):
                bonus = self._roll(chest, rows, "weight_extra", state)
            goods = [self._deliver(db, account_id, row, owned_now) for row in picked]
            extra_goods = [self._deliver(db, account_id, bonus, owned_now)] if bonus else []
            big = any(r["rare"] for r in picked) or bool(bonus and bonus["rare"])

            state["lottery_count_weekly"] = int(state["lottery_count_weekly"]) + count
            db.execute(
                """UPDATE gacha_state SET lottery_count_weekly=?, next_free_time=?, not_got_num=?,
                   first_draw_reward_num=? WHERE account_id=? AND chest_id=?""",
                (
                    state["lottery_count_weekly"], state["next_free_time"], state["not_got_num"],
                    state["first_draw_reward_num"], account_id, chest_id,
                ),
            )
            reward_ids = [int(r["item_id"]) for r in picked] + ([int(bonus["item_id"])] if bonus else [])
            db.execute(
                """INSERT INTO lottery_draws(account_id,chest_id,draw_count,cost_gems,reward_ids_json,created_at)
                   VALUES(?,?,?,?,?,?)""",
                (account_id, chest_id, len(reward_ids), cost_gems, json.dumps(reward_ids), int(now)),
            )
            tickets_left = self._owned(db, account_id, ticket_id) if ticket_id else 0
        logging.info(
            "Luck Royale draw account=%d chest=%d type=%d paid=%s rewards=%s weekly=%d luck=%d",
            account_id, chest_id, gacha_type, consume, reward_ids, state["lottery_count_weekly"], state["not_got_num"],
        )
        return _encode_schema(
            "AccountLotteryRes",
            {
                "lottery_goods": goods, "reward_goods": [], "extra_one_goods": extra_goods,
                "lottery_count_weekly": state["lottery_count_weekly"], "next_free_time": state["next_free_time"],
                "limit_purchase_count_one": 0, "limit_purchase_count_ten": 0,
                "not_got_num": state["not_got_num"], "first_draw_reward_num": state["first_draw_reward_num"],
                "exchange_item_num": tickets_left, "has_big_reward": big,
            },
        )

    def exchange_extra_reward(self, account_id: int, chest_id: int, condition_num: int) -> bytes:
        now = time.time()
        chest = self._chest(chest_id, now)
        reward = next((r for r in chest.get("extra_rewards", []) if int(r["cond"]) == condition_num), None)
        if reward is None:
            raise GachaError("BR_LOTTERY_ER_INVALID_CONDITION_NUM")
        granted: list[bytes] = []
        with self.store.lock, self.store._connect() as db:
            db.execute("BEGIN IMMEDIATE")
            self.store._ensure_account(db, account_id)
            state = self._state(db, account_id, chest, now)
            if condition_num in state["exchanged"]:
                raise GachaError("BR_LOTTERY_ER_ALREADY_GOT_THIS_WEEK")
            if int(state["lottery_count_weekly"]) < condition_num:
                raise GachaError("BR_LOTTERY_ER_INVALID_CONDITION_NUM")
            for item_id, num in reward["items"]:
                self._grant(db, account_id, int(item_id), int(num), 0, 0)
                granted.append(_encode_item({"item_id": int(item_id), "cnt": int(num)}))
            state["exchanged"].append(condition_num)
            db.execute(
                "UPDATE gacha_state SET exchanged_json=? WHERE account_id=? AND chest_id=?",
                (json.dumps(state["exchanged"]), account_id, chest_id),
            )
        award = _encode_schema("AwardData", {"items": granted, "coins": 0, "gems": 0, "exps": 0})
        return _encode_schema(
            "ExchangeGachaExtraRewardRes", {"award_data": award, "exchanged_reward_list": state["exchanged"]}
        )

    def special_exchange_desc_response(self, account_id: int) -> bytes:
        with self.store.lock, self.store._connect() as db:
            bought = {
                (int(r["forge_tab_id"]), int(r["item_id"])): int(r["times"])
                for r in db.execute("SELECT * FROM gacha_forge WHERE account_id=?", (account_id,)).fetchall()
            }
        entries = [
            _encode_schema(
                "ChestSpecialExchangeDesc",
                {
                    "forge_tab_id": e["forge_tab_id"], "tab_name": e["tab_name"], "item_id": e["item_id"],
                    "item_num": e["item_num"], "sort_id": e["sort_id"], "added_time": "2018-09-05 06:11:59",
                    "expire_time": "2099-12-31 23:59:59", "limited_purchase_times": e.get("limit", 0),
                    "language": "en", "image_url": "", "is_show": True,
                    "exchange_items": [self._award_desc(int(e["cost_item_id"]), int(e["cost_num"]))],
                    "reward_level": e.get("reward_level", 0), "real_image_url": "",
                    "purchase_times": bought.get((int(e["forge_tab_id"]), int(e["item_id"])), 0),
                },
            )
            for e in sorted(self.forge, key=lambda x: int(x["sort_id"]))
        ]
        return _encode_schema("GetGachaSpecialExchangeDescRes", {"chest_special_exchange_descs": entries})

    def special_exchange(self, account_id: int, forge_tab_id: int, item_id: int, exchange_cnt: int) -> bytes:
        entry = next(
            (e for e in self.forge if int(e["forge_tab_id"]) == forge_tab_id and int(e["item_id"]) == item_id), None
        )
        if entry is None:
            raise GachaError("BR_LOTTERY_INVALID_NOT_FOUND_ITEM")
        if exchange_cnt < 1 or exchange_cnt > 99:
            raise GachaError("BR_LOTTERY_INVALID_EXCHANGE_CNT")
        cost_id = int(entry["cost_item_id"])
        cost = int(entry["cost_num"]) * exchange_cnt
        gain = int(entry["item_num"]) * exchange_cnt
        with self.store.lock, self.store._connect() as db:
            db.execute("BEGIN IMMEDIATE")
            self.store._ensure_account(db, account_id)
            row = db.execute(
                "SELECT times FROM gacha_forge WHERE account_id=? AND forge_tab_id=? AND item_id=?",
                (account_id, forge_tab_id, item_id),
            ).fetchone()
            times = int(row[0]) if row else 0
            limit = int(entry.get("limit", 0))
            if limit and times + exchange_cnt > limit:
                raise GachaError("BR_LOTTERY_EXCHANGE_OVER_PURCHASE_LIMITED")
            if self._owned(db, account_id, cost_id) < cost:
                raise GachaError("BR_LOTTERY_INVALID_EXCHANGE_CNT")
            db.execute(
                "UPDATE inventory SET cnt=cnt-? WHERE account_id=? AND item_id=?", (cost, account_id, cost_id)
            )
            self._grant(db, account_id, item_id, gain, int(entry.get("item_type", 0)), 0)
            db.execute(
                """INSERT INTO gacha_forge(account_id,forge_tab_id,item_id,times) VALUES(?,?,?,?)
                   ON CONFLICT(account_id,forge_tab_id,item_id) DO UPDATE SET times=times+excluded.times""",
                (account_id, forge_tab_id, item_id, exchange_cnt),
            )
            times += exchange_cnt
        data = _encode_schema(
            "ExchangeChangeData",
            {
                "trans_id": secrets.randbits(48),
                "add_item_list": [_encode_item({"item_id": item_id, "cnt": gain, "item_type": int(entry.get("item_type", 0))})],
                "del_item_list": [_encode_item({"item_id": cost_id, "cnt": cost})],
                "coins_delta": 0, "gems_delta": 0, "gop_gems_delta": 0, "reason": 0, "sub_reason": 0,
                "gop_gems": 0, "gop_total_topup": 0, "gop_total_free": 0,
                "exchangeAward": [
                    _encode_schema(
                        "ExchangedAward",
                        {
                            "origin_award_type": GACHA_AWARD_ITEM, "origin_award_id": cost_id, "origin_award_num": cost,
                            "dest_award_type": GACHA_AWARD_ITEM, "dest_award_id": item_id, "dest_award_num": gain,
                        },
                    )
                ],
                "check_bundle": False,
            },
        )
        return _encode_schema("DoGachaSpecialExchangeRes", {"data": data, "purchase_times": times})


GACHA_ROUTES = {
    "getgachadesc", "getgachainfo", "getgachaspecialexchangedesc", "getgachaprobability", "getlotteryprobability",
    "exchangegachaextrareward", "purchasegacha", "accountlottery", "lottery", "dogachaspecialexchange",
}

AD_TYPE_GACHA           = 3
AD_TYPE_GACHA_ACTIVITY_BG1 = 14
AD_TYPE_GACHA_ACTIVITY_BG2 = 15
AD_TYPE_GACHA_SPLASHBANNER = 20


def _encode_advert_desc(id_: int, type_: int, sort_id: int, language: str,
                         url: str, sub_type: int, go_pos: int = 0,
                         start: str = "2018-01-01 00:00:00",
                         end: str = "2099-12-31 23:59:59") -> bytes:
    return b"".join([
        _field_varint(1, id_),
        _field_varint(2, type_),
        _field_varint(3, sort_id),
        _field_bytes(4, language),
        _field_bytes(5, url),
        _field_bytes(6, start),
        _field_bytes(7, end),
        _field_varint(8, go_pos),
        _field_varint(9, sub_type),
        _field_bytes(10, ""),
        _field_varint(11, 0),
    ])


_CDN_PNG_CACHE: dict[str, bytes] = {}


def _encode_png_rgba(width: int, height: int, rows: list[bytes]) -> bytes:
    def chunk(ctype: bytes, data: bytes) -> bytes:
        return struct.pack("!I", len(data)) + ctype + data + struct.pack("!I", zlib.crc32(ctype + data) & 0xFFFFFFFF)

    ihdr = struct.pack("!IIBBBBB", width, height, 8, 6, 0, 0, 0)
    raw = b"".join(b"\x00" + r for r in rows)
    idat = zlib.compress(raw, 6)
    return b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", ihdr) + chunk(b"IDAT", idat) + chunk(b"IEND", b"")


def _render_gacha_tab_png(kind: str) -> bytes:
    w, h = 218, 118
    themes = {
        "4": ((20, 65, 165), (55, 145, 245), (170, 235, 255)),
        "5": ((160, 105, 10), (240, 185, 35), (255, 245, 160)),
        "6": ((65, 20, 95), (225, 105, 20), (255, 195, 70)),
    }
    c0, c1, hi = themes.get(kind, themes["4"])
    cx, cy = w // 2, h // 2
    rows: list[bytes] = []
    for y in range(h):
        t = y / max(1, h - 1)
        br = int(c0[0] + (c1[0] - c0[0]) * t)
        bg = int(c0[1] + (c1[1] - c0[1]) * t)
        bb = int(c0[2] + (c1[2] - c0[2]) * t)
        row = bytearray(w * 4)
        for x in range(w):
            r, g, b, a = br, bg, bb, 255
            if x < 4 or x >= w - 4 or y < 4 or y >= h - 4:
                r, g, b = hi[0], hi[1], hi[2]
            dx = x - cx
            dy = y - cy
            if kind == "4":
                adx, ady = abs(dx), abs(dy)
                if dy >= -36 and dy <= 38 and (adx * 0.9 + ady * 1.1) <= 38:
                    r, g, b = hi[0], hi[1], hi[2]
                    if adx + ady < 16:
                        r, g, b = 255, 255, 255
            elif kind == "5":
                dist2 = dx * dx + dy * dy
                if dist2 <= 34 * 34:
                    r, g, b = hi[0], hi[1], hi[2]
                    if dist2 <= 22 * 22:
                        r, g, b = c1[0], c1[1], c1[2]
                    if abs(dx) <= 14 and dy >= -14 and dy <= 10 and (dy > 0 or abs(dx) in (0, 1, 10, 11, 12)):
                        r, g, b = 255, 255, 220
            else:
                if (dx * dx) / (38.0 * 38.0) + (dy * dy) / (30.0 * 30.0) <= 1.0:
                    r, g, b = 245, 125, 20
                    if (-18 <= dx <= -6 and -10 <= dy <= -2) or (6 <= dx <= 18 and -10 <= dy <= -2) or (abs(dx) <= 18 and 8 <= dy <= 16):
                        r, g, b = 255, 235, 90
                elif abs(dx) <= 5 and -38 <= dy <= -26:
                    r, g, b = 70, 170, 50
            idx = x * 4
            row[idx] = max(0, min(255, r))
            row[idx + 1] = max(0, min(255, g))
            row[idx + 2] = max(0, min(255, b))
            row[idx + 3] = a
        rows.append(bytes(row))
    return _encode_png_rgba(w, h, rows)


def _render_banner_png(color_top: tuple[int, int, int], color_bot: tuple[int, int, int]) -> bytes:
    w, h = 256, 128
    rows: list[bytes] = []
    for y in range(h):
        t = y / max(1, h - 1)
        r = int(color_top[0] + (color_bot[0] - color_top[0]) * t)
        g = int(color_top[1] + (color_bot[1] - color_top[1]) * t)
        b = int(color_top[2] + (color_bot[2] - color_top[2]) * t)
        pixel = bytes((r, g, b, 255))
        rows.append(pixel * w)
    return _encode_png_rgba(w, h, rows)


def get_cdn_png(name: str) -> bytes | None:
    clean = name.strip().lower()
    if clean in _CDN_PNG_CACHE:
        return _CDN_PNG_CACHE[clean]
    if clean and "/" not in clean and "\\" not in clean and ".." not in clean:
        asset_path = Path(__file__).resolve().parent / "cdn" / clean
        if asset_path.is_file():
            data = asset_path.read_bytes()
            _CDN_PNG_CACHE[clean] = data
            return data
    data: bytes | None = None
    if clean in ("gacha_tab_4.png", "gacha_tab_5.png", "gacha_tab_6.png"):
        data = _render_gacha_tab_png(clean.split("_")[-1].split(".")[0])
    elif clean == "gacha_bg_4.png":
        data = _render_banner_png((15, 45, 130), (35, 105, 200))
    elif clean == "gacha_bg_5.png":
        data = _render_banner_png((120, 75, 10), (210, 150, 30))
    elif clean == "gacha_bg_6.png":
        data = _render_banner_png((50, 15, 75), (170, 75, 20))
    elif clean in ("gacha_banner.png", "activity_banner_1.png", "activity_banner_2.png", "lobby_ad_1.png", "lobby_ad_2.png"):
        palette = {
            "gacha_banner.png": ((30, 50, 120), (140, 60, 180)),
            "activity_banner_1.png": ((25, 85, 145), (20, 40, 80)),
            "activity_banner_2.png": ((160, 65, 25), (85, 25, 55)),
            "lobby_ad_1.png": ((25, 85, 145), (20, 40, 80)),
            "lobby_ad_2.png": ((160, 65, 25), (85, 25, 55)),
        }[clean]
        data = _render_banner_png(*palette)
    if data is not None:
        _CDN_PNG_CACHE[clean] = data
    return data


def build_get_ads_res(
    language: str = "en",
    base_url: str = f"http://{DEFAULT_HTTP_HOST}:{DEFAULT_HTTP_PORT}",
) -> bytes:
    prefix = base_url.rstrip("/")
    items: list[bytes] = []
    for sort_id, chest_id in enumerate((4, 5, 6), 1):
        items.append(_encode_advert_desc(
            id_=chest_id * 100 + 1,
            type_=AD_TYPE_GACHA,
            sort_id=sort_id,
            language=language,
            url=f"{prefix}/cdn/gacha_tab_{chest_id}.png",
            sub_type=chest_id,
            go_pos=0,
        ))
    for sort_id, chest_id in enumerate((4, 5, 6), 1):
        items.append(_encode_advert_desc(
            id_=chest_id * 10000 + 1,
            type_=AD_TYPE_GACHA,
            sort_id=sort_id,
            language=language,
            url=f"{prefix}/cdn/gacha_bg_{chest_id}.png",
            sub_type=chest_id,
            go_pos=1,
        ))
    for sort_id, chest_id in enumerate((4, 5, 6), 1):
        items.append(_encode_advert_desc(
            id_=chest_id,
            type_=AD_TYPE_GACHA,
            sort_id=sort_id,
            language=language,
            url=f"{prefix}/cdn/gacha_banner.png",
            sub_type=chest_id,
            go_pos=15,
        ))
    items.append(_encode_advert_desc(
        id_=201,
        type_=AD_TYPE_GACHA_ACTIVITY_BG1,
        sort_id=1,
        language=language,
        url=f"{prefix}/cdn/gacha_bg_4.png",
        sub_type=4,
        go_pos=0,
    ))
    items.append(_encode_advert_desc(
        id_=202,
        type_=AD_TYPE_GACHA_ACTIVITY_BG2,
        sort_id=2,
        language=language,
        url=f"{prefix}/cdn/gacha_bg_6.png",
        sub_type=6,
        go_pos=0,
    ))
    items.append(_encode_advert_desc(
        id_=301,
        type_=10,
        sort_id=1,
        language=language,
        url=f"{prefix}/cdn/lobby_ad_1.png",
        sub_type=0,
        go_pos=15,
    ))
    items.append(_encode_advert_desc(
        id_=302,
        type_=10,
        sort_id=2,
        language=language,
        url=f"{prefix}/cdn/lobby_ad_2.png",
        sub_type=0,
        go_pos=0,
    ))
    items.append(_encode_advert_desc(
        id_=303,
        type_=11,
        sort_id=1,
        language=language,
        url=f"{prefix}/cdn/activity_banner_1.png",
        sub_type=0,
        go_pos=15,
    ))
    items.append(_encode_advert_desc(
        id_=304,
        type_=11,
        sort_id=2,
        language=language,
        url=f"{prefix}/cdn/activity_banner_2.png",
        sub_type=0,
        go_pos=0,
    ))
    return b"".join(_field_bytes(1, item) for item in items)



def _resolve_login_player(players_db_path: Path | None, body: bytes) -> tuple[int, str] | None:
    if players_db_path is None or not players_db_path.is_file():
        return None
    candidates: list[str] = []
    try:
        fields = parse_proto_fields(body)
        for vals in fields.values():
            for v in vals:
                if isinstance(v, bytes):
                    try:
                        s = v.decode("utf-8", "strict").strip()
                        if 3 <= len(s) <= 128:
                            candidates.append(s)
                    except UnicodeDecodeError:
                        pass
    except ValueError:
        pass
    now = int(time.time())
    with sqlite3.connect(str(players_db_path)) as db:
        for cand in candidates:
            row = db.execute(
                "SELECT p.account_id, p.username FROM player_sessions s "
                "JOIN players p ON p.account_id = s.account_id "
                "WHERE (s.token = ? OR p.open_id = ?) AND s.expires_at > ? "
                "ORDER BY s.expires_at DESC LIMIT 1",
                (cand, cand, now),
            ).fetchone()
            if row:
                return int(row[0]), str(row[1])
            row = db.execute(
                "SELECT account_id, username FROM players WHERE open_id = ? LIMIT 1",
                (cand,),
            ).fetchone()
            if row:
                return int(row[0]), str(row[1])
        row = db.execute(
            "SELECT p.account_id, p.username FROM player_sessions s "
            "JOIN players p ON p.account_id = s.account_id "
            "WHERE s.expires_at > ? ORDER BY s.rowid DESC LIMIT 1",
            (now,),
        ).fetchone()
        if row:
            return int(row[0]), str(row[1])
    return None


def make_http_handler(
    nickname: str,
    region: str,
    tcp_host: str,
    tcp_port: int,
    store: LocalStore,
    http_port: int = DEFAULT_HTTP_PORT,
    players_db_path: Path | None = DEFAULT_PLAYERS_DB,
    active_sessions: dict[str, int] | None = None,
):
    luck = LuckRoyale(store)
    active_state = active_sessions if active_sessions is not None else {"_latest": DEFAULT_ACCOUNT_ID}

    class Handler(http.server.BaseHTTPRequestHandler):
        protocol_version = "HTTP/1.1"

        def log_message(self, fmt: str, *args: object) -> None:
            logging.debug("HTTP " + fmt, *args)

        def _send_png(self, payload: bytes) -> None:
            self.send_response(200)
            self.send_header("Content-Type", "image/png")
            self.send_header("Content-Length", str(len(payload)))
            self.send_header("Connection", "close")
            self.end_headers()
            self.wfile.write(payload)
            self.close_connection = True

        def do_GET(self) -> None:
            path = urlsplit(self.path).path
            if path.startswith("/cdn/"):
                png = get_cdn_png(path.rsplit("/", 1)[-1])
                if png is not None:
                    self._send_png(png)
                    logging.info("HTTP GET CDN %s bytes=%d", path, len(png))
                    return
                self.send_error(404)
                return
            logging.info("HTTP GET %s", path)
            payload, response_name = self._dispatch(path, b"")
            self._send_proto(payload)
            logging.info("HTTP returned %s bytes=%d", response_name, len(payload))

        def do_POST(self) -> None:
            length = int(self.headers.get("Content-Length", "0"))
            if length < 0 or length > MAX_PACKET:
                self.send_error(413)
                return
            body = self.rfile.read(length) if length else b""
            path = urlsplit(self.path).path
            tail = path.rstrip("/").rsplit("/", 1)[-1].lower()
            is_login = tail in {"login", "platformlogin"}
            try:
                tags = protobuf_field_numbers(body)
                tag_text = ",".join(map(str, tags)) if tags else "none"
            except ValueError:
                tag_text = "invalid-protobuf"
            logging.info("HTTP POST %s body_bytes=%d request_tags=%s", path, length, tag_text)
            payload, response_name = self._dispatch(path, body, is_login=is_login)
            self._send_proto(payload)
            logging.info("HTTP returned %s bytes=%d", response_name, len(payload))

        def _dispatch(
            self,
            path: str,
            body: bytes,
            *,
            is_login: bool = False,
        ) -> tuple[bytes, str]:
            host_hdr = (self.headers.get("Host") or "").strip()
            req_host = host_hdr.split(":", 1)[0] if host_hdr else "127.0.0.1"
            if not req_host or req_host == "0.0.0.0":
                req_host = "127.0.0.1"
            effective_tcp_host = req_host if tcp_host in {"0.0.0.0", ""} else tcp_host
            base_url = f"http://{req_host}:{http_port}"
            peer_ip = self.client_address[0]
            account_id = int(active_state.get(peer_ip) or active_state.get("_latest") or DEFAULT_ACCOUNT_ID)
            tail = path.rstrip("/").rsplit("/", 1)[-1].lower()
            if is_login:
                resolved = _resolve_login_player(players_db_path, body)
                if resolved is not None:
                    account_id, resolved_name = resolved
                    active_state[peer_ip] = account_id
                    active_state["_latest"] = account_id
                    active_state[f"host:{peer_ip}"] = req_host
                    store.set_nickname(account_id, resolved_name)
                coins, gems = store.wallet_values(account_id)
                prog = store.account_progress(account_id)
                rstate = current_rank_state(
                    db_rank=int(prog["rank"]),
                    db_max_rank=int(prog["max_rank"]),
                    db_points=int(prog["ranking_points"]),
                )
                logging.info("LoginRes account_id=%d lobby endpoint=%s:%d", account_id, effective_tcp_host, tcp_port)
                return (
                    build_login_res(
                        store.nickname_for(account_id, nickname),
                        region,
                        effective_tcp_host,
                        tcp_port,
                        account_id=account_id,
                        coins=coins,
                        gems=gems,
                        level=int(prog["level"]),
                        exp=int(prog["exp"]),
                        clan_id=int(prog["clan_id"]),
                        rank_state=rstate,
                        include_last_season=bool(prog.get("need_last_season", 0)),
                    ),
                    "LoginRes",
                )
            if tail == "logingetdesc":
                avatar_ids = list(store.profile_avatar_ids())
                logging.info("LoginGetDesc profile configs=%d", len(avatar_ids))
                return (
                    build_login_desc_res(
                        avatar_ids,
                        advert_res=build_get_ads_res("en", base_url=base_url),
                        activity_res=build_activity_desc_res(base_url=base_url),
                        gacha_res=luck.desc_response(),
                        ranking_res=build_ranking_season_config_res(),
                        avatar_res=build_avatar_skill_slots_res(avatar_ids),
                    ),
                    "LoginDescRes",
                )
            if tail == "getunlockprofileinfo":
                avatar_ids = list(store.profile_avatar_ids())
                logging.info("GetUnlockProfileInfo profile configs=%d", len(avatar_ids))
                return build_unlock_profile_info_res(avatar_ids), "GetUnlockProfileInfoRes"
            if tail == "logingetsplash":
                return build_login_splash_res(store, account_id, region, base_url=base_url), "LoginSplashRes"
            if tail in {"getgameopeninginfo", "getmapopeninginfo"}:
                response = build_game_opening_info_res()
                logging.info(
                    "Served HTTP GameOpeningInfoRes maps=%s match_modes=%s bytes=%d",
                    [(r[1], r[2]) for r in _opening_rows()],
                    sorted({r[0] for r in _opening_rows()}),
                    len(response),
                )
                return response, "GameOpeningInfoRes"
            if tail == "logingetprofile":
                profile_state = normalized_profile_state(store, account_id)
                avatar_id = int(profile_state["avatar_id"])
                avatar_ids = list(store.profile_avatar_ids())
                skills_map = store.avatar_skills_map(account_id)
                skill_ids = store.skill_ids()
                logging.info(
                    "LoginGetProfile selected=%d clothes=%s profiles=%d skills=%d",
                    avatar_id,
                    list(profile_state["clothes"]),
                    len(avatar_ids),
                    len(skill_ids),
                )
                return (
                    build_login_profile_res(
                        account_id,
                        avatar_id,
                        avatar_ids,
                        skin_color=int(profile_state["skin_color"]),
                        clothes=list(profile_state["clothes"]),
                        skills_by_avatar=skills_map,
                        skill_ids=skill_ids,
                    ),
                    "LoginProfileRes",
                )
            if tail in {"getmyavatarlist", "getprofiles"}:
                profile_state = normalized_profile_state(store, account_id)
                avatar_id = int(profile_state["avatar_id"])
                avatar_ids = list(store.profile_avatar_ids())
                skills_map = store.avatar_skills_map(account_id)
                logging.info(
                    "GetMyAvatarList selected=%d clothes=%s profiles=%d",
                    avatar_id,
                    list(profile_state["clothes"]),
                    len(avatar_ids),
                )
                return (
                    build_profile_list_res(
                        avatar_id,
                        avatar_ids,
                        skin_color=int(profile_state["skin_color"]),
                        clothes=list(profile_state["clothes"]),
                        skills_by_avatar=skills_map,
                    ),
                    "GetProfileListRes",
                )
            if tail in {"getskilllist", "getskills"}:
                return build_skill_list_res(account_id, store.skill_ids()), "GetSkillListRes"
            if tail == "getavatarskillslots":
                return build_avatar_skill_slots_res(list(store.profile_avatar_ids())), "GetAvatarSkillSlotsRes"
            if tail == "getplatformprofile":
                return (
                    build_platform_profile_res(
                        account_id,
                        store.nickname_for(account_id, nickname),
                    ),
                    "PlatformProfileRes",
                )
            if tail == "getagoratoken":
                return _field_bytes(1, ""), "GetAgoraTokenRes"
            if tail == "getfriendids":
                fids = store.friend_ids(account_id)
                return _pack_uints(1, fids), "AccountIDSlice"
            if tail == "getfriend":
                fids = store.friend_ids(account_id)
                online_set = {v for v in active_state.values() if isinstance(v, int)}
                chunks = [
                    _field_bytes(
                        1,
                        store._encode_account_with_presence(
                            fid, region, nickname, is_online=(fid in online_set)
                        ),
                    )
                    for fid in fids
                ]
                return b"".join(chunks), "AccountFriendRes"
            if tail == "getfriendrequestlist":
                adders = store.friend_request_adders(account_id)
                online_set = set(active_state.values())
                chunks = [
                    _field_bytes(
                        1,
                        store._encode_account_with_presence(
                            fid, region, nickname, is_online=(fid in online_set)
                        ),
                    )
                    for fid in adders
                ]
                return b"".join(chunks), "AccountFriendRes"
            if tail == "requestaddingfriend":
                fields = parse_proto_fields(body) if body else {}
                adder = _scalar(fields, 1, 0) or account_id
                addee = _scalar(fields, 2, 0)
                store.add_friend_request(adder, addee)
                return b"", "Empty"
            if tail == "confirmfriendrequest":
                fields = parse_proto_fields(body) if body else {}
                adder = _scalar(fields, 1, 0)
                addee = _scalar(fields, 2, 0) or account_id
                if adder > 0:
                    store.confirm_friend_request(adder, addee)
                return b"", "Empty"
            if tail == "declinefriendrequest":
                fields = parse_proto_fields(body) if body else {}
                adder = _scalar(fields, 1, 0)
                addee = _scalar(fields, 2, 0) or account_id
                if adder > 0:
                    store.decline_friend_request(adder, addee)
                return b"", "Empty"
            if tail == "removefriend":
                fields = parse_proto_fields(body) if body else {}
                remover = _scalar(fields, 1, 0) or account_id
                removee = _scalar(fields, 2, 0)
                if removee > 0:
                    store.remove_friend(remover, removee)
                return _field_varint(1, removee), "RemoveFriendRes"
            if tail in {"fuzzysearchaccountbyname", "getrecommendedfriend", "getaccountinfobyaccountid"}:
                fields = parse_proto_fields(body) if body else {}
                matches: list[int] = []
                if tail == "fuzzysearchaccountbyname":
                    q = _str_field(fields, 1).strip().lower()
                    found_ids: list[int] = []
                    if q and players_db_path is not None and players_db_path.is_file():
                        with sqlite3.connect(str(players_db_path)) as pdb:
                            rows = pdb.execute(
                                "SELECT account_id FROM players WHERE username_lower LIKE ? AND account_id != ? LIMIT 20",
                                (f"%{q}%", account_id),
                            ).fetchall()
                            found_ids.extend(int(r[0]) for r in rows)
                    if q:
                        with store.lock, store._connect() as sdb:
                            srows = sdb.execute(
                                "SELECT account_id FROM local_account_profile WHERE LOWER(nickname) LIKE ? AND account_id != ? LIMIT 20",
                                (f"%{q}%", account_id),
                            ).fetchall()
                            found_ids.extend(int(r[0]) for r in srows)
                    if q.isdigit():
                        qid = int(q)
                        if qid > 0 and qid != account_id:
                            found_ids.append(qid)
                    matches = list(dict.fromkeys(found_ids))[:20]
                elif tail == "getaccountinfobyaccountid":
                    target_id = _scalar(fields, 1, 0)
                    if target_id > 0:
                        matches = [target_id]
                else:
                    existing = set(store.friend_ids(account_id))
                    existing.add(account_id)
                    if players_db_path is not None and players_db_path.is_file():
                        with sqlite3.connect(str(players_db_path)) as pdb:
                            rows = pdb.execute("SELECT account_id FROM players ORDER BY account_id DESC LIMIT 25").fetchall()
                            matches = [int(r[0]) for r in rows if int(r[0]) not in existing]
                online_set = set(active_state.values())
                chunks = [
                    _field_bytes(
                        1,
                        store._encode_account_with_presence(
                            mid, region, nickname, is_online=(mid in online_set)
                        ),
                    )
                    for mid in matches
                ]
                return b"".join(chunks), "AccountFriendRes"
            if tail == "getpresencebyaccountids":
                fields = parse_proto_fields(body) if body else {}
                req_ids = _packed_uints(fields, 1)
                online_set = set(active_state.values())
                chunks = []
                for pid in req_ids:
                    st = 1 if int(pid) in online_set else 0
                    chunks.append(_field_bytes(1, _field_varint(1, int(pid)) + _field_bytes(2, region) + _field_varint(3, st)))
                return b"".join(chunks), "AccountListPresenceRes"
            if tail == "logingetbroadcast":
                payload = build_login_broadcast_res(store, region, store.nickname_for(account_id, nickname))
                logging.info("LoginGetBroadcast -> LoginBroadcastRes bytes=%d (edit assets/lobby-social.json)", len(payload))
                return payload, "LoginBroadcastRes"
            if tail == "getscrollmarquee":
                fields = parse_proto_fields(body) if body else {}
                lang = _str_field(fields, 2) or _str_field(fields, 1) or "en"
                return build_scroll_marquee_res(store, region, lang), "ScrollMarqueeRes"
            if tail == "getbroadcastlist":
                silence_off, _ = store.get_broadcast_state(account_id)
                payload = build_broadcast_list_res(
                    store,
                    store.nickname_for(account_id, nickname),
                    silence_switch=not silence_off,
                )
                return payload, "GetBroadcastListRes"
            if tail == "getbroadcastswitch":
                enabled, _ = store.get_broadcast_state(account_id)
                return _field_varint(1, 1 if enabled else 0), "GetBroadcastSwitchRes"
            if tail == "setbroadcastswitch":
                fields = parse_proto_fields(body) if body else {}
                enabled = bool(_scalar(fields, 3, 1))
                store.set_broadcast_switch(account_id, enabled)
                return b"", "Empty"
            if tail == "getbroadcastsubswitch":
                _, closed = store.get_broadcast_state(account_id)
                return _pack_uints(1, closed), "GetBroadcastSubSwitchRes"
            if tail == "setbroadcastsubswitch":
                fields = parse_proto_fields(body) if body else {}
                store.set_broadcast_sub_switch(account_id, _scalar(fields, 1, 0), bool(_scalar(fields, 2, 1)))
                return b"", "Empty"
            if tail == "getmaillist":
                return store.mail_list_response(account_id, store.nickname_for(account_id, nickname)), "GetMailListRes"
            if tail == "readmail":
                fields = parse_proto_fields(body) if body else {}
                mail_ids = _packed_uints(fields, 4) or _packed_uints(fields, 1)
                status = _scalar(fields, 5, 0) or _scalar(fields, 2, 1)
                return store.read_mail_response(account_id, mail_ids, status), "ReadMailRes"
            if tail == "getactivitydesc":
                fields = parse_proto_fields(body) if body else {}
                lang = _str_field(fields, 3) or _str_field(fields, 1) or "en"
                return build_activity_desc_res(base_url=base_url, language=lang), "GetActivityDescRes"
            if tail == "getactivityrewards":
                fields = parse_proto_fields(body) if body else {}
                act_ids = _packed_uints(fields, 4) or _packed_uints(fields, 1)
                return store.claim_activity_rewards(account_id, act_ids), "GetRewardsRes"
            if tail == "activitytrigger":
                return store.activity_info_list(account_id), "GetActivityInfoRes"
            if tail == "getepinfo":
                ep_now = int(time.time())
                ep_res = b"".join(
                    [
                        _field_varint(1, 1),
                        _field_varint(4, 1),
                        _field_varint(5, ep_now - 86400),
                        _field_varint(6, ep_now + 30 * 86400),
                        _field_varint(7, 1),
                        _field_varint(8, 1),
                        _field_varint(10, 1),
                    ]
                )
                return ep_res, "GetEPInfoRes"
            if tail == "getattendance":
                return build_attendance_res(), "GetAttendanceRes"
            if tail == "getdailyrankingreward":
                return build_daily_ranking_reward_res(), "GetDailyRankingRewardRes"
            if tail == "getcardsandiapinfo":
                return build_cards_and_iap_info_res(), "GetCardsAndIAPInfoRes"
            if tail in GACHA_ROUTES:
                payload, response_name = self._gacha(tail, body, account_id)
                logging.info("Luck Royale %s -> %s bytes=%d%s", tail, response_name, len(payload),
                             "" if payload else "  (EMPTY - see warning above)")
                return payload, response_name
            if tail in ("getads", "getadvert"):
                fields = parse_proto_fields(body) if body else {}
                lang = "en"
                if 2 in fields and isinstance(fields[2][-1], bytes):
                    lang = fields[2][-1].decode("utf-8", "replace") or "en"
                payload = build_get_ads_res(lang, base_url=base_url)
                logging.info("GetAds -> GetAdvertRes entries=%d bytes=%d", payload.count(b"\x0a"), len(payload))
                return payload, "GetAdvertRes"
            if any(word in tail for word in ("gacha", "lottery", "chest", "luck", "forge")):
                logging.warning("UNROUTED gacha-like request tail=%r body_bytes=%d - tell me this name", tail, len(body))
            try:
                request_fields = parse_proto_fields(body)
            except ValueError as exc:
                logging.warning("HTTP invalid protobuf for %s: %s", path, exc)
                return b"", "empty protobuf (invalid request)"
            if tail == "modifynickname":
                raw_name = request_fields.get(1, [b""])[-1]
                if not isinstance(raw_name, bytes):
                    return b"", "nickname rejected: malformed request"
                try:
                    new_name = store.set_nickname(account_id, raw_name.decode("utf-8"))
                except (UnicodeDecodeError, ValueError) as exc:
                    logging.warning("Rejected local nickname update: %s", exc)
                    return b"", "nickname rejected"
                response = _field_bytes(1, new_name)
                if _scalar(request_fields, 2):
                    response += _field_varint(2, 1)
                logging.info("Persisted nickname change for account=%d", account_id)
                return response, "ModifyNicknameReq"
            if tail == "chooseslots":
                slots = _packed_uints(request_fields, 1)
                response = store.selected_items_response(account_id, slots=slots)
                logging.info("Persisted %d selected collection slots for account=%d", len(slots), account_id)
                return response, "GetAccountSelectedItemsRes"
            if tail == "chooseloadout":
                loadouts = _packed_uints(request_fields, 4) or _packed_uints(request_fields, 1)
                response = store.selected_items_response(account_id, loadouts=loadouts)
                logging.info("Persisted %d selected loadouts for account=%d", len(loadouts), account_id)
                return response, "ChooseLoadoutRes"
            if tail == "chooseemote":
                slot_id = _scalar(request_fields, 1)
                emote_id = _scalar(request_fields, 2)
                response = store.selected_items_response(
                    account_id, emote=(slot_id, emote_id)
                )
                logging.info(
                    "Persisted emote selection for account=%d slot=%d emote=%d",
                    account_id,
                    slot_id,
                    emote_id,
                )
                return response, "GetAccountSelectedItemsRes"
            if tail == "chooseheadpic":
                response = store.selected_items_response(
                    account_id, head_pic=_scalar(request_fields, 1)
                )
                return response, "GetAccountSelectedItemsRes"
            if tail == "choosebanner":
                response = store.selected_items_response(
                    account_id, banner_id=_scalar(request_fields, 1)
                )
                return response, "GetAccountSelectedItemsRes"
            if tail == "chooseshow":
                response = store.selected_items_response(
                    account_id, shows=_packed_uints(request_fields, 4)
                )
                return response, "GetAccountSelectedItemsRes"
            if tail in {"getstore", "getstoreinfo", "store"}:
                return store.store_response(account_id), "GetStoreRes"
            if tail in {"getaccountwallet", "accountwallet", "getwallet"}:
                if account_id != account_id:
                    logging.info(
                        "Mapped local wallet request account=%d to account=%d",
                        account_id,
                        account_id,
                    )
                return store.wallet_response(account_id), "GetAccountWalletRes"
            if tail in {"getbackpack", "getaccountbackpack"}:
                if account_id != account_id:
                    logging.info(
                        "Mapped local backpack request account=%d to account=%d",
                        account_id,
                        account_id,
                    )
                return store.backpack_response(account_id), "GetAccountBackpackRes"
            if tail in {"getaccountitems", "accountitems", "getitems"}:
                if account_id != account_id:
                    logging.info(
                        "Mapped local inventory request account=%d to account=%d",
                        account_id,
                        account_id,
                    )
                return store.items_response(account_id), "GetAccountItemsRes"
            if tail == "getcollectionhide":
                return build_collection_hide_res(), "GetHideCollectionsRes"
            if tail == "getplayerpersonalshow":
                pfields = parse_proto_fields(body) if body else {}
                profile_account_id = _scalar(pfields, 1, 0) or account_id
                profile_state = normalized_profile_state(store, profile_account_id)
                prog = store.account_progress(profile_account_id)
                rstate = current_rank_state(
                    db_rank=int(prog["rank"]),
                    db_max_rank=int(prog["max_rank"]),
                    db_points=int(prog["ranking_points"]),
                )
                skills_map = store.avatar_skills_map(profile_account_id)
                avatar_id = int(profile_state["avatar_id"])
                nick = store.nickname_for(profile_account_id, nickname)
                clan_basic_bytes, cap_basic_bytes = store.clan_basic_data(profile_account_id, region, nick)
                logging.info(
                    "Served personal profile account=%d avatar=%d banner=%d head_pic=%d rank=%d rp=%d",
                    profile_account_id,
                    avatar_id,
                    int(profile_state["banner_id"]),
                    int(profile_state["head_pic"]),
                    rstate["rank"],
                    rstate["points"],
                )
                return (
                    build_player_personal_show_res(
                        profile_account_id,
                        nick,
                        region,
                        avatar_id,
                        skin_color=int(profile_state["skin_color"]),
                        clothes=list(profile_state["clothes"]),
                        equiped_skills=skills_map.get(avatar_id),
                        banner_id=int(profile_state["banner_id"]),
                        head_pic=int(profile_state["head_pic"]),
                        level=int(prog["level"]),
                        exp=int(prog["exp"]),
                        clan_name=str(prog["clan_name"]),
                        rank_state=rstate,
                        clan_basic_info=clan_basic_bytes,
                        captain_basic_info=cap_basic_bytes,
                    ),
                    "AccountPersonalShowInfo",
                )
            if tail == "getcurorrecentrankingconfig":
                return build_ranking_season_config_res(), "GetCurrentOrRecentRankingSeasonConfigRes"
            if tail == "getplayerrankinginfo":
                prog = store.account_progress(account_id)
                rstate = store.rank_state(account_id)
                return (
                    build_player_ranking_info_res(
                        account_id,
                        rank_state=rstate,
                        include_last_season=bool(prog.get("need_last_season", 0)),
                    ),
                    "PlayerRankingInfoRes",
                )
            if tail == "resetneedlastseasoninfo":
                store.reset_need_last_season_info(account_id)
                return b"", "Empty"
            if tail == "getplayerrankingseasonstats":
                fields = parse_proto_fields(body) if body else {}
                sid = _scalar(fields, 1, RANK_SEASON_ID)
                stats = store.ranking_season_stats(account_id, sid)
                return build_player_ranking_season_stats_res(account_id, stats), "PlayerRankingSeasonStats"
            if tail == "getplayerstats":
                fields = parse_proto_fields(body) if body else {}
                match_mode = _scalar(fields, 2, 0)
                return store.player_stats_response(account_id, match_mode=match_mode), "GetPlayerStatsRes"
            if tail == "getmatchstatshistory":
                return store.match_history_response(account_id), "GetMatchStatsList"
            if tail == "unlockskillslot":
                fields = parse_proto_fields(body) if body else {}
                profile_state = normalized_profile_state(store, account_id)
                if isinstance(fields.get(2, [None])[-1], bytes):
                    avatar_id = _scalar(fields, 4, 0) or int(profile_state["avatar_id"])
                    slot_id = _scalar(fields, 5, 1)
                elif _scalar(fields, 1, 0) > 1000000000:
                    avatar_id = _scalar(fields, 2, 0) or int(profile_state["avatar_id"])
                    slot_id = _scalar(fields, 3, 1)
                else:
                    avatar_id = _scalar(fields, 1, 0) or int(profile_state["avatar_id"])
                    slot_id = _scalar(fields, 2, 1)
                if avatar_id not in store.profile_avatar_ids():
                    avatar_id = int(profile_state["avatar_id"])
                slots = store.unlock_skill_slot(account_id, avatar_id, slot_id)
                profile = build_avatar_profile(
                    avatar_id,
                    selected=avatar_id == int(profile_state["avatar_id"]),
                    skin_color=int(profile_state["skin_color"]) if avatar_id == int(profile_state["avatar_id"]) else 0,
                    clothes=list(profile_state["clothes"]) if avatar_id == int(profile_state["avatar_id"]) else None,
                    equiped_skills=slots,
                )
                change_data = _encode_schema(
                    "ExchangeChangeData",
                    {
                        "trans_id": int(time.time() * 1000),
                        "coins_delta": 0,
                        "gems_delta": 0,
                        "reason": 0,
                        "sub_reason": 0,
                        "gop_gems": 0,
                        "check_bundle": False,
                    },
                )
                return _field_bytes(1, profile) + _field_bytes(2, change_data), "UnlockSkillSlotRes"
            if tail == "equipskill":
                fields = parse_proto_fields(body) if body else {}
                profile_state = normalized_profile_state(store, account_id)
                if _scalar(fields, 1, 0) > 1000000000:
                    avatar_id = _scalar(fields, 2, 0) or int(profile_state["avatar_id"])
                    slot_id = _scalar(fields, 3, 0)
                    skill_id = _scalar(fields, 4, 0)
                else:
                    avatar_id = _scalar(fields, 1, 0) or int(profile_state["avatar_id"])
                    slot_id = _scalar(fields, 2, 0)
                    skill_id = _scalar(fields, 3, 0)
                if avatar_id not in store.profile_avatar_ids():
                    avatar_id = int(profile_state["avatar_id"])
                slots = store.equip_skill(account_id, avatar_id, slot_id, skill_id)
                logging.info(
                    "Equipped skill account=%d avatar=%d slot=%d skill=%d",
                    account_id,
                    avatar_id,
                    slot_id,
                    skill_id,
                )
                profile = build_avatar_profile(
                    avatar_id,
                    selected=avatar_id == int(profile_state["avatar_id"]),
                    skin_color=int(profile_state["skin_color"]) if avatar_id == int(profile_state["avatar_id"]) else 0,
                    clothes=list(profile_state["clothes"]) if avatar_id == int(profile_state["avatar_id"]) else None,
                    equiped_skills=slots,
                )
                return _field_bytes(1, profile), "EquipSkillRes"
            if tail == "unlockprofile":
                fields = parse_proto_fields(body)
                legacy_level = fields.get(2, [None])[-1]
                if isinstance(legacy_level, int):
                    avatar_id = _scalar(fields, 1, 0)
                    unlock_level = _scalar(fields, 2, 1)
                    currency_type = _scalar(fields, 3, 0)
                else:
                    avatar_id = _scalar(fields, 4, 0)
                    unlock_level = _scalar(fields, 5, 1)
                    currency_type = _scalar(fields, 6, 0)
                if not store.unlock_avatar(account_id, avatar_id):
                    avatar_id = CLIENT_PROFILE_AVATAR_IDS[0]
                    store.unlock_avatar(account_id, avatar_id)
                logging.info(
                    "Unlocked profile avatar=%d level=%d currency_type=%d",
                    avatar_id,
                    unlock_level,
                    currency_type,
                )
                profile = build_avatar_profile(
                    avatar_id,
                    selected=False,
                    unlocked_level=max(1, unlock_level),
                    equiped_skills=store.avatar_skills_map(account_id).get(avatar_id),
                )
                return _field_bytes(1, profile), "UnlockProfileRes"
            if tail == "selectprofile":
                fields = parse_proto_fields(body)
                avatar_id = _scalar(fields, 1, 0)
                if avatar_id not in store.profile_avatar_ids():
                    avatar_id = CLIENT_PROFILE_AVATAR_IDS[0]
                store.unlock_avatar(account_id, avatar_id)
                profile_state = store.set_profile(account_id, avatar_id=avatar_id)
                logging.info("Persisted selected avatar for account=%d avatar=%d", account_id, avatar_id)
                return (
                    _field_bytes(
                        1,
                        build_avatar_profile(
                            avatar_id,
                            skin_color=int(profile_state["skin_color"]),
                            clothes=list(profile_state["clothes"]),
                            equiped_skills=store.avatar_skills_map(account_id).get(avatar_id),
                        ),
                    ),
                    "SelectProfileRes",
                )
            if tail == "changeclothes":
                fields = parse_proto_fields(body)
                profile_account_id = account_id
                profile_state = normalized_profile_state(store, profile_account_id)
                avatar_id = _scalar(fields, 1, 0) or int(profile_state["avatar_id"])
                if avatar_id not in store.profile_avatar_ids():
                    avatar_id = int(profile_state["avatar_id"])
                clothes = _packed_uints(fields, 2)
                skin_color = _scalar(fields, 3, 0)
                profile_state = store.set_profile(
                    profile_account_id,
                    avatar_id=avatar_id,
                    clothes=clothes,
                    skin_color=skin_color,
                )
                logging.info(
                    "Persisted outfit for account=%d avatar=%d clothes=%s skin=%d",
                    profile_account_id,
                    avatar_id,
                    clothes,
                    skin_color,
                )
                profile = build_avatar_profile(
                    avatar_id,
                    skin_color=int(profile_state["skin_color"]),
                    clothes=list(profile_state["clothes"]),
                    equiped_skills=store.avatar_skills_map(profile_account_id).get(avatar_id),
                )
                return _field_bytes(1, profile), "ChangeClothesRes"
            if tail == "getrandomclanlist":
                return store.search_clans_bundle(), "ClanInfoBundleRes"
            if tail == "getclaninfobyclanid":
                cid = _scalar(request_fields, 1, 0) or int(store.account_progress(account_id)["clan_id"])
                return store.get_clan_info_bytes(cid), "ClanInfo"
            if tail == "getclaninfobyclanname":
                return store.search_clans_bundle(_str_field(request_fields, 1), exact=True), "ClanInfoBundleRes"
            if tail == "fuzzysearchclanbyname":
                return store.search_clans_bundle(_str_field(request_fields, 1), exact=False), "ClanInfoBundleRes"
            if tail == "createclan":
                cname = _str_field(request_fields, 1)
                if 8 in request_fields or isinstance(request_fields.get(4, [None])[-1], bytes):
                    ann = _str_field(request_fields, 3)
                    slogan = _str_field(request_fields, 4)
                    entry_type = _scalar(request_fields, 8, 2) or _scalar(request_fields, 6, 2)
                else:
                    ann = _str_field(request_fields, 3)
                    slogan = _str_field(request_fields, 4)
                    entry_type = _scalar(request_fields, 6, 2)
                nick = store.nickname_for(account_id, nickname)
                return store.create_clan(account_id, cname, slogan, ann, entry_type, region, nick), "ClanInfo"
            if tail == "getclanmembers":
                cid = _scalar(request_fields, 1, 0) or int(store.account_progress(account_id)["clan_id"])
                return store.get_clan_members_bytes(cid, region, store.nickname_for(account_id, nickname)), "ClanMemberListWithAccountInfo"
            if tail == "getclanapplicantlistbyclanid":
                cid = _scalar(request_fields, 1, 0) or int(store.account_progress(account_id)["clan_id"])
                return store.get_clan_applicants_bytes(cid, region), "AccountInfoBasicBundleRes"
            if tail == "requestjoinclan":
                cid = _scalar(request_fields, 3, 0) or _scalar(request_fields, 1, 0)
                nick = store.nickname_for(account_id, nickname)
                return store.request_join_clan(account_id, cid, region, nick), "ClanIDRes"
            if tail == "approvejoinclanapplication":
                app_id = _scalar(request_fields, 1, 0)
                cid = _scalar(request_fields, 2, 0) or int(store.account_progress(account_id)["clan_id"])
                store.process_clan_application(cid, app_id, True)
                return b"", "Empty"
            if tail == "declinejoinclanapplication":
                app_id = _scalar(request_fields, 1, 0)
                cid = _scalar(request_fields, 2, 0) or int(store.account_progress(account_id)["clan_id"])
                store.process_clan_application(cid, app_id, False)
                return b"", "Empty"
            if tail == "modifyclaninfo":
                if 5 in request_fields:
                    cid = _scalar(request_fields, 2, 0)
                    ann = _str_field(request_fields, 3)
                    slogan = _str_field(request_fields, 4)
                    etype = _scalar(request_fields, 5, 0)
                else:
                    cid = _scalar(request_fields, 1, 0)
                    ann = _str_field(request_fields, 2)
                    slogan = _str_field(request_fields, 3)
                    etype = _scalar(request_fields, 4, 0)
                cid = cid or int(store.account_progress(account_id)["clan_id"])
                store.modify_clan_info(cid, ann, slogan, etype)
                return b"", "Empty"
            if tail == "modifyclanname":
                if 4 in request_fields:
                    cid = _scalar(request_fields, 2, 0)
                    cname = _str_field(request_fields, 3)
                else:
                    cid = _scalar(request_fields, 1, 0)
                    cname = _str_field(request_fields, 2)
                cid = cid or int(store.account_progress(account_id)["clan_id"])
                store.modify_clan_name(cid, cname)
                return b"", "Empty"
            if tail == "quitclan":
                cid = _scalar(request_fields, 1, 0) or int(store.account_progress(account_id)["clan_id"])
                store.quit_clan(account_id, cid)
                return b"", "Empty"
            if tail == "dismissclan":
                cid = _scalar(request_fields, 1, 0) or int(store.account_progress(account_id)["clan_id"])
                store.dismiss_clan(cid)
                return b"", "Empty"
            if tail == "removeclanmember":
                cid = _scalar(request_fields, 1, 0) or int(store.account_progress(account_id)["clan_id"])
                target_id = _scalar(request_fields, 3, 0) or _scalar(request_fields, 2, 0)
                if target_id:
                    store.quit_clan(target_id, cid)
                return b"", "Empty"
            if tail == "extendclanscale":
                cid = _scalar(request_fields, 2, 0) or _scalar(request_fields, 1, 0) or int(store.account_progress(account_id)["clan_id"])
                return store.extend_clan_scale(cid), "ExtendClanScaleRes"
            if tail == "clansignin":
                do_sign = bool(_scalar(request_fields, 2, 0))
                return store.clan_signin(account_id, do_sign), "ClanSignInRes"
            if tail == "getclansigninrewardsbylevel":
                clvl = _scalar(request_fields, 2, 0) or _scalar(request_fields, 1, 1)
                return store.clan_signin_rewards_by_level(account_id, clvl), "ClanSignInRes"
            if tail == "claimsigninreward":
                return store.claim_signin_reward(account_id), "ClanSignInRes"
            if tail == "getclanraceinfo":
                cid = _scalar(request_fields, 1, 0) or int(store.account_progress(account_id)["clan_id"])
                return store.clan_race_info(account_id, cid, region), "GetClanRaceInfoRes"
            if tail in ("claimclanraceaward", "exchangeawardwithrp"):
                cid = _scalar(request_fields, 2, 0) or _scalar(request_fields, 1, 0)
                stage = _scalar(request_fields, 3, 1) if tail == "exchangeawardwithrp" else 1
                return store.claim_clan_race_award(account_id, cid, stage, region), "GetClanRaceInfoRes"
            if tail == "getclanweekleaderboardinfo":
                now_ts = int(time.time())
                week_key = datetime.datetime.now().strftime("%Y%W")
                return _field_bytes(1, week_key) + _field_varint(2, now_ts + 7 * 86400), "GetClanWeekLeaderboardInfoRes"
            if tail == "leaderboard":
                main_type = _scalar(request_fields, 1, 0)
                if main_type >= 1000:
                    return store.clan_leaderboard(account_id), "ClanLeaderboardRes"
                page_index = _scalar(request_fields, 5, 0)
                page_size = _scalar(request_fields, 6, 50) or 50
                req_region = _str_field(request_fields, 8) or region
                rows_map: dict[int, str] = {account_id: store.nickname_for(account_id, nickname)}
                if players_db_path is not None and players_db_path.is_file():
                    with sqlite3.connect(str(players_db_path)) as pdb:
                        for aid_r, uname_r in pdb.execute("SELECT account_id, username FROM players").fetchall():
                            rows_map[int(aid_r)] = str(uname_r)
                scored: list[tuple[float, int, str, dict[str, int], dict[str, int]]] = []
                for aid_i, uname_r in rows_map.items():
                    pr = store.account_progress(aid_i)
                    st = store.ranking_season_stats(aid_i, RANK_SEASON_ID)
                    if main_type in (2, 4):
                        sc = float(st["kills"])
                    elif main_type in (3, 5):
                        sc = float(st["wins"])
                    else:
                        sc = float(pr["ranking_points"])
                    scored.append((sc, aid_i, uname_r, pr, st))
                scored.sort(key=lambda x: (-x[0], x[1]))
                start_idx = max(0, page_index) * max(1, page_size)
                end_idx = start_idx + max(1, page_size)
                items_bytes: list[bytes] = []
                self_item = b""
                for pos, (sc, aid_i, uname_r, pr, st) in enumerate(scored, 1):
                    sel_s = store.selected_items_state(aid_i)
                    basic = build_account_info_basic(
                        aid_i,
                        uname_r,
                        req_region,
                        banner_id=int(sel_s.get("banner_id", 0)),
                        head_pic=int(sel_s.get("head_pic", 0)),
                        level=int(pr["level"]),
                        exp=int(pr["exp"]),
                        rank_state=current_rank_state(
                            db_rank=int(pr["rank"]),
                            db_max_rank=int(pr["max_rank"]),
                            db_points=int(pr["ranking_points"]),
                        ),
                    )
                    stat_bytes = b"".join([
                        _field_varint(1, aid_i),
                        _field_varint(2, int(st["games_played"])),
                        _field_varint(3, int(st["wins"])),
                        _field_varint(4, int(st["kills"])),
                    ])
                    prof_bytes = b"".join([
                        _field_bytes(1, basic),
                        _field_bytes(2, stat_bytes),
                        _field_varint(3, int(pr["rank"])),
                        _field_varint(4, int(pr["ranking_points"])),
                    ])
                    item_bytes = b"".join([
                        _field_varint(1, aid_i),
                        _field_double(2, sc),
                        _field_bytes(3, prof_bytes),
                        _field_varint(4, pos),
                    ])
                    if start_idx < pos <= end_idx:
                        items_bytes.append(_field_bytes(1, item_bytes))
                    if aid_i == account_id:
                        self_item = item_bytes
                if self_item:
                    items_bytes.append(_field_bytes(2, self_item))
                return b"".join(items_bytes), "AccountLeaderboardRes"
            if tail in {"gettopndailyleaderboard", "getdailyleaderboardbyaccountid"}:
                entries: list[bytes] = []
                if players_db_path is not None and players_db_path.is_file():
                    with sqlite3.connect(str(players_db_path)) as pdb:
                        prows = pdb.execute("SELECT account_id, username FROM players").fetchall()
                    scored: list[tuple[int, int, str, int, int]] = []
                    for aid_r, uname_r in prows:
                        aid_i = int(aid_r)
                        pr = store.account_progress(aid_i)
                        scored.append((int(pr["ranking_points"]), aid_i, str(uname_r), int(pr["rank"]), int(pr["level"])))
                    scored.sort(key=lambda x: (-x[0], x[1]))
                    for idx, (rp_v, aid_i, uname_r, rk_v, lvl_v) in enumerate(scored[:50], 1):
                        entries.append(
                            _field_bytes(
                                1,
                                b"".join([
                                    _field_varint(1, aid_i),
                                    _field_bytes(2, uname_r),
                                    _field_varint(3, rk_v),
                                    _field_varint(4, rp_v),
                                    _field_varint(5, idx),
                                    _field_varint(6, lvl_v),
                                    _field_bytes(7, region),
                                ]),
                            )
                        )
                return b"".join(entries), "DailyLeaderboardRes"
            if "report" in tail:
                logging.info("PLAYER-REPORT account=%d endpoint=%s bytes=%d", account_id, tail, len(body))
                return b"", "Empty"
            if tail == "purchase":
                payload, message = store.purchase_response(account_id, body)
                logging.info("Purchase account=%d %s", account_id, message)
                return payload, "PurchaseRes" if payload else "empty protobuf (purchase rejected)"
            logging.warning(
                "UNIMPLEMENTED endpoint tail=%r body_bytes=%d (answered empty) - send me this line if its screen is blank",
                tail, len(body),
            )
            return b"", "empty protobuf for unimplemented endpoint"

        def _gacha(self, tail: str, body: bytes, account_id: int = DEFAULT_ACCOUNT_ID) -> tuple[bytes, str]:
            names = {
                "getgachadesc": "GetGachaDescRes",
                "getgachainfo": "GetGachaInfoRes",
                "getgachaspecialexchangedesc": "GetGachaSpecialExchangeDescRes",
                "getgachaprobability": "GetLotteryProbabilityRes",
                "getlotteryprobability": "GetLotteryProbabilityRes",
                "exchangegachaextrareward": "ExchangeGachaExtraRewardRes",
                "purchasegacha": "AccountLotteryRes",
                "accountlottery": "AccountLotteryRes",
                "lottery": "AccountLotteryRes",
                "dogachaspecialexchange": "DoGachaSpecialExchangeRes",
            }
            response_name = names[tail]
            try:
                try:
                    fields = parse_proto_fields(body) if body else {}
                except ValueError as exc:
                    logging.warning("%s: unparseable request body (%s); answering anyway", response_name, exc)
                    fields = {}
                if tail == "getgachadesc":
                    return luck.desc_response(), response_name
                if tail == "getgachainfo":
                    return luck.info_response(_scalar(fields, 1, account_id) or account_id), response_name
                if tail == "getgachaspecialexchangedesc":
                    account = _scalar(fields, 1, account_id) or account_id
                    return luck.special_exchange_desc_response(account), response_name
                if tail in {"getgachaprobability", "getlotteryprobability"}:
                    return luck.probability_response(_scalar(fields, 1)), response_name
                if tail == "exchangegachaextrareward":
                    account = _scalar(fields, 3, account_id) or account_id
                    return luck.exchange_extra_reward(account, _scalar(fields, 4), _scalar(fields, 5)), response_name
                if tail == "dogachaspecialexchange":
                    account = _scalar(fields, 1, account_id) or account_id
                    return (
                        luck.special_exchange(account, _scalar(fields, 4), _scalar(fields, 5), _scalar(fields, 6, 1)),
                        response_name,
                    )
                is_account_req = any(isinstance(v, bytes) for tag in (2, 3) for v in fields.get(tag, [])) or 4 in fields
                if is_account_req:
                    account = _scalar(fields, 1, account_id) or account_id
                    chest_id, draw_type, sub_id = _scalar(fields, 4), _scalar(fields, 5), _scalar(fields, 7)
                else:
                    account = account_id
                    chest_id, draw_type, sub_id = _scalar(fields, 1), _scalar(fields, 2), _scalar(fields, 3)
                return luck.purchase(account, chest_id, draw_type, sub_id), response_name
            except GachaError as exc:
                logging.warning("%s rejected: %s", response_name, exc.key)
                return b"", response_name
            except ValueError as exc:
                logging.warning("%s bad request: %s", response_name, exc)
                return b"", response_name

        def _send_proto(self, payload: bytes) -> None:
            self.send_response(200)
            self.send_header("Content-Type", "application/x-protobuf")
            self.send_header("Content-Length", str(len(payload)))
            self.send_header("Connection", "close")
            self.end_headers()
            if payload:
                self.wfile.write(payload)
            self.close_connection = True

    return Handler


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--auth-host", default=DEFAULT_AUTH_HOST)
    parser.add_argument("--auth-port", type=int, default=DEFAULT_AUTH_PORT)
    parser.add_argument("--guest-db", type=Path, default=DEFAULT_GUEST_DB)
    parser.add_argument("--players-db", type=Path, default=DEFAULT_PLAYERS_DB)
    parser.add_argument("--http-host", default=DEFAULT_HTTP_HOST)
    parser.add_argument("--http-port", type=int, default=DEFAULT_HTTP_PORT)
    parser.add_argument("--tcp-host", default=DEFAULT_TCP_HOST)
    parser.add_argument("--tcp-port", type=int, default=DEFAULT_TCP_PORT)
    parser.add_argument("--battle-host", default=DEFAULT_BATTLE_HOST)
    parser.add_argument("--battle-port", type=int, default=DEFAULT_BATTLE_PORT)
    parser.add_argument("--nickname", default="LocalPlayer")
    parser.add_argument("--region", default="ASIA")
    parser.add_argument(
        "--catalog",
        type=Path,
        default=SERVER_DIR / "assets" / "freefire-store-catalog.json",
    )
    parser.add_argument(
        "--state-db",
        type=Path,
        default=SERVER_DIR / "config" / "freefire-local-state.sqlite3",
    )
    parser.add_argument(
        "--item-catalog",
        type=Path,
        default=SERVER_DIR / "assets" / "freefire-item-catalog.json",
    )
    parser.add_argument(
        "--empty-inventory",
        action="store_true",
        help="do not seed each account with all IDs from the bundled Item catalog",
    )
    parser.add_argument("--log-file", type=Path, default=DEFAULT_LOG_PATH)
    parser.add_argument("--verbose", action="store_true")
    return parser.parse_args()


class _ColorFormatter(logging.Formatter):
    _RESET = "\x1b[0m"
    _DIM = "\x1b[90m"
    _BOLD = "\x1b[1m"
    _LEVEL_COLORS = {
        logging.DEBUG: "\x1b[36m",
        logging.INFO: "\x1b[92m",
        logging.WARNING: "\x1b[93m",
        logging.ERROR: "\x1b[91m",
        logging.CRITICAL: "\x1b[97;41m",
    }
    _TAG_COLORS = (
        ("PLAYER-AUTH", "\x1b[96m"),
        ("MATCHMAKING", "\x1b[95m"),
        ("TCP_GROUP", "\x1b[94m"),
        ("UDP ", "\x1b[93m"),
        ("BATTLE", "\x1b[91m"),
        ("ADB ", "\x1b[92m"),
        ("HTTP ", "\x1b[36m"),
    )

    def format(self, record: logging.LogRecord) -> str:
        ts = self.formatTime(record, "%H:%M:%S")
        lvl_color = self._LEVEL_COLORS.get(record.levelno, "")
        lvl = f"{lvl_color}{record.levelname:<7}{self._RESET}"
        msg = record.getMessage()
        for prefix, col in self._TAG_COLORS:
            if prefix in msg:
                msg = f"{col}{msg}{self._RESET}"
                break
        if record.exc_info:
            msg = f"{msg}\n{self.formatException(record.exc_info)}"
        return f"{self._DIM}{ts}{self._RESET} {lvl} {msg}"


def _print_banner(args: argparse.Namespace, store: LocalStore) -> None:
    banner = (
        "\n\x1b[93m"
        "  ____            _           _   _   _                                          \n"
        " |  _ \\ _ __ ___ (_) ___  ___| |_| | | | ___ _ __ _ __ ___   __ _ _ __   ___  ___ \n"
        " | |_) | '__/ _ \\| |/ _ \\/ __| __| |_| |/ _ \\ '__| '_ ` _ \\ / _` | '_ \\ / _ \\/ __|\n"
        " |  __/| | | (_) | |  __/ (__| |_|  _  |  __/ |  | | | | | | (_| | | | | (_) \\__ \\\n"
        " |_|   |_|  \\___// |\\___|\\___|\\__|_| |_|\\___|_|  |_| |_| |_|\\__,_|_| |_|\\___/|___/\n"
        "               |__/                                                               \n"
        "\x1b[0m"
        "\x1b[96m  ================================================================================\x1b[0m\n"
        f"  \x1b[1mRegion:\x1b[0m {args.region:<8}  "
        f"\x1b[1mAuth:\x1b[0m {args.auth_host}:{args.auth_port}  "
        f"\x1b[1mHTTP:\x1b[0m {args.http_host}:{args.http_port}  "
        f"\x1b[1mTCP:\x1b[0m {args.tcp_host}:{args.tcp_port}  "
        f"\x1b[1mUDP:\x1b[0m {args.battle_port}\n"
        f"  \x1b[1mCatalog:\x1b[0m {len(store.catalog)} store items  |  "
        f"\x1b[1mDefinitions:\x1b[0m {len(store.item_catalog)} items  |  "
        f"\x1b[1mLog:\x1b[0m {args.log_file.name}\n"
        "\x1b[96m  ================================================================================\x1b[0m\n"
    )
    print(banner, flush=True)


def main() -> None:
    if os.name == "nt":
        os.system("")
    args = parse_args()
    args.log_file.parent.mkdir(parents=True, exist_ok=True)
    stream_handler = logging.StreamHandler()
    stream_handler.setFormatter(_ColorFormatter())
    file_handler = logging.FileHandler(args.log_file, encoding="utf-8")
    file_handler.setFormatter(logging.Formatter("%(asctime)s %(levelname)s %(message)s"))
    logging.basicConfig(
        level=logging.DEBUG if args.verbose else logging.INFO,
        handlers=[stream_handler, file_handler],
    )

    servers: list[http.server.ThreadingHTTPServer | ThreadedTCPServer] = []
    threads: list[threading.Thread] = []
    battle_server: BattleServer | None = None

    try:
        guest_server = make_guest_server(args.auth_host, args.auth_port, args.guest_db, args.players_db)
        servers.append(guest_server)
        store = LocalStore(
            args.state_db,
            args.catalog,
            args.item_catalog,
            unlock_all_items=not args.empty_inventory,
        )
        _print_banner(args, store)
        active_sessions: dict[str, int] = {"_latest": DEFAULT_ACCOUNT_ID}
        tcp = ThreadedTCPServer((args.tcp_host, args.tcp_port), LobbyTCPHandler)
        tcp.store = store
        tcp.region = args.region
        tcp.nickname = args.nickname
        tcp.battle_host = args.battle_host
        tcp.active_sessions = active_sessions
        battle_server = BattleServer(
            host="0.0.0.0",
            port=args.battle_port,
            on_match_result=store.record_match_result,
            on_push_tcp=tcp.push_notify,
        )
        battle_server.start()
        tcp.battle_server = battle_server
        servers.append(tcp)
        lobby_http = http.server.ThreadingHTTPServer(
            (args.http_host, args.http_port),
            make_http_handler(
                args.nickname,
                args.region,
                args.tcp_host,
                args.tcp_port,
                store,
                args.http_port,
                args.players_db,
                active_sessions,
            ),
        )
        servers.append(lobby_http)

        for server, name in (
            (guest_server, "freefire-guest-auth"),
            (tcp, "freefire-lobby-tcp"),
            (lobby_http, "freefire-lobby-http"),
        ):
            thread = threading.Thread(target=server.serve_forever, name=name, daemon=True)
            thread.start()
            threads.append(thread)

        logging.info("ProjectHermanos 1.25.3 server ready")
        logging.info("Guest auth listening at %s:%d", args.auth_host, args.auth_port)
        logging.info("Lobby HTTP listening at %s:%d", args.http_host, args.http_port)
        logging.info("Lobby TCP listening at %s:%d", args.tcp_host, args.tcp_port)
        logging.info("Store catalog entries: %d", len(store.catalog))
        logging.info("Item definitions: %d; unlock all: %s", len(store.item_catalog), not args.empty_inventory)
        while True:
            time.sleep(0.5)
    except KeyboardInterrupt:
        logging.info("Stopping local guest and lobby servers")
    finally:
        if battle_server is not None:
            battle_server.stop()
        for server, thread in zip(servers, threads):
            if thread.is_alive():
                server.shutdown()
            server.server_close()
        for server in servers[len(threads):]:
            server.server_close()

if __name__ == "__main__":
    main()