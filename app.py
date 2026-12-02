import os
import secrets
import string
import sys
import uuid
import json
import base64
import sqlite3
import subprocess
import time
import threading
import socket
import struct
import urllib.parse
import shutil
import platform
import csv
import io
import zipfile
import tempfile
from pathlib import Path
from datetime import datetime, timedelta
from flask import Flask, render_template, request, jsonify, Response, redirect, url_for, session, send_file
from werkzeug.security import generate_password_hash, check_password_hash
from werkzeug.middleware.proxy_fix import ProxyFix

try:
    import telebot
except ImportError:
    telebot = None

app = Flask(__name__)
# Trust one reverse proxy (Railway edge or Caddy); expose the container only through it.
app.wsgi_app = ProxyFix(app.wsgi_app, x_for=1, x_proto=1, x_host=1)
app.config.update(
    SESSION_COOKIE_HTTPONLY=True,
    SESSION_COOKIE_SAMESITE="Lax",
    SESSION_COOKIE_SECURE=os.environ.get("COOKIE_SECURE", "0").lower() in ("1", "true", "yes"),
    PERMANENT_SESSION_LIFETIME=timedelta(hours=12),
)
# Railway/VPS persistent storage: set DATA_DIR=/data when using a mounted volume.
DATA_DIR = os.environ.get("DATA_DIR", ".")
Path(DATA_DIR).mkdir(parents=True, exist_ok=True)
def load_or_create_secret():
    configured = os.environ.get("SECRET_KEY") or os.environ.get("FLASK_SECRET_KEY")
    if configured:
        return configured
    secret_path = os.path.join(DATA_DIR, "instance_secret.key")
    try:
        if os.path.exists(secret_path):
            return Path(secret_path).read_text(encoding="utf-8").strip()
        value = secrets.token_urlsafe(48)
        Path(secret_path).write_text(value, encoding="utf-8")
        try:
            os.chmod(secret_path, 0o600)
        except OSError:
            pass
        return value
    except OSError:
        # Ephemeral fallback; production deployments should set SECRET_KEY explicitly.
        return secrets.token_urlsafe(48)

app.secret_key = load_or_create_secret()

@app.after_request
def apply_security_headers(response):
    """Apply baseline browser security headers to every response."""
    response.headers.setdefault("X-Content-Type-Options", "nosniff")
    response.headers.setdefault("X-Frame-Options", "DENY")
    response.headers.setdefault("Referrer-Policy", "strict-origin-when-cross-origin")
    response.headers.setdefault("Permissions-Policy", "camera=(), microphone=(), geolocation=()")
    if request.is_secure:
        response.headers.setdefault("Strict-Transport-Security", "max-age=31536000; includeSubDomains")
    if request.path.startswith(("/sub/", "/api/sub/", "/api/subscription-status/", "/login")):
        response.headers.setdefault("Cache-Control", "no-store, max-age=0")
    return response

ADMIN_USERNAME = os.environ.get("ADMIN_USER", "Admin")
ADMIN_PASSWORD = os.environ.get("ADMIN_PASS")

XRAY_PORT = 10000
XRAY_API_PORT = 10085
FLASK_PORT = int(os.environ.get("FLASK_PORT", "5000"))

DB_PATH = os.path.join(DATA_DIR, "users.db")
XRAY_CONFIG_PATH = os.path.join(DATA_DIR, "xray_config.json")
NGINX_CONFIG_PATH = os.path.join(DATA_DIR, "nginx.conf")

ONLINE_USERS = {}
ONLINE_THRESHOLD = 90
XRAY_STATS_LOCK = threading.Lock()
STATS_SOURCE_LAST_OK = 0.0
STATS_SOURCE_LAST_ERROR = ""
STATS_POLL_SECONDS = max(5, int(os.environ.get("STATS_POLL_SECONDS", "15")))
LOGIN_ATTEMPTS = {}
LOGIN_ATTEMPTS_LOCK = threading.Lock()
LOGIN_MAX_ATTEMPTS = 8
LOGIN_WINDOW_SECONDS = 900

def get_db():
    conn = sqlite3.connect(DB_PATH, check_same_thread=False)
    conn.row_factory = sqlite3.Row
    return conn

def audit_event(action, target="", details=""):
    """Store a minimal admin audit entry; never include submitted passwords or tokens."""
    try:
        conn = get_db()
        conn.execute(
            "INSERT INTO audit_logs(created_at,action,target,details,ip_address) VALUES(?,?,?,?,?)",
            (datetime.now().isoformat(timespec="seconds"), str(action)[:80], str(target)[:160],
             str(details)[:500], str(request.remote_addr or "")[:80])
        )
        conn.commit()
        conn.close()
    except Exception as exc:
        print("Audit log write failed:", exc)


def init_db():
    conn = get_db()
    c = conn.cursor()

    c.execute("""
        CREATE TABLE IF NOT EXISTS users (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            name TEXT UNIQUE NOT NULL,
            uuid TEXT UNIQUE NOT NULL,
            quota_gb REAL DEFAULT 0,
            used_bytes INTEGER DEFAULT 0,
            expire_days INTEGER DEFAULT 30,
            created_at TEXT,
            enabled INTEGER DEFAULT 1
        )
    """)

    c.execute("""
        CREATE TABLE IF NOT EXISTS settings (
            key TEXT PRIMARY KEY,
            value TEXT
        )
    """)

    # Keep Xray's cumulative counters so app/container restarts do not lose
    # the interval between a traffic read and SQLite persistence.
    c.execute("""
        CREATE TABLE IF NOT EXISTS xray_stats_snapshot (
            email TEXT PRIMARY KEY,
            uplink INTEGER NOT NULL DEFAULT 0,
            downlink INTEGER NOT NULL DEFAULT 0,
            updated_at TEXT
        )
    """)

    c.execute("""
        CREATE TABLE IF NOT EXISTS audit_logs (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            created_at TEXT NOT NULL,
            action TEXT NOT NULL,
            target TEXT DEFAULT '',
            details TEXT DEFAULT '',
            ip_address TEXT DEFAULT ''
        )
    """)

    # Backward-compatible migration for existing users.db files.
    columns = {row[1] for row in c.execute("PRAGMA table_info(users)").fetchall()}
    for column, definition in (
        ("upload_bytes", "INTEGER NOT NULL DEFAULT 0"),
        ("download_bytes", "INTEGER NOT NULL DEFAULT 0"),
        ("stats_updated_at", "TEXT"),
    ):
        if column not in columns:
            c.execute(f"ALTER TABLE users ADD COLUMN {column} {definition}")
    # Preserve usage from older versions, where used_bytes was an aggregate.
    c.execute("UPDATE users SET download_bytes=used_bytes WHERE upload_bytes=0 AND download_bytes=0 AND used_bytes>0")

    conn.commit()
    conn.close()

def get_setting(key, default=""):
    try:
        conn = get_db()
        c = conn.cursor()
        c.execute("SELECT value FROM settings WHERE key=?", (key,))
        row = c.fetchone()
        conn.close()
        return row[0] if row else default
    except Exception:
        return default

def set_setting(key, value):
    try:
        conn = get_db()
        c = conn.cursor()
        c.execute("INSERT OR REPLACE INTO settings (key, value) VALUES (?, ?)", (key, str(value)))
        conn.commit()
        conn.close()
        return True
    except Exception as e:
        print("Error saving setting:", e)
        return False

def get_admin_credentials():
    # Credentials changed in the admin UI take precedence after the first login.
    settings_file = os.path.join(DATA_DIR, "panel_settings.json")
    if os.path.exists(settings_file):
        try:
            data = json.loads(Path(settings_file).read_text(encoding="utf-8"))
            return data.get("username", "Admin"), data.get("password", "")
        except Exception:
            pass

    env_user = os.environ.get("ADMIN_USER", "Admin")
    env_pass = os.environ.get("ADMIN_PASS")
    if env_pass is not None:
        return env_user, env_pass

    # First-run password is generated and persisted; no shared weak password is baked in.
    password_file = os.environ.get("ADMIN_PASSWORD_FILE", os.path.join(DATA_DIR, "initial_admin_password.txt"))
    try:
        if os.path.exists(password_file):
            password = Path(password_file).read_text(encoding="utf-8").strip()
        else:
            alphabet = string.ascii_letters + string.digits + "!@#$%_-"
            password = "".join(secrets.choice(alphabet) for _ in range(22))
            Path(password_file).write_text(password, encoding="utf-8")
            try:
                os.chmod(password_file, 0o600)
            except OSError:
                pass
            print(f"[FineVPN] Initial admin password stored in {password_file}; set ADMIN_PASS for production.")
        return "Admin", password
    except OSError as exc:
        raise RuntimeError("Set ADMIN_PASS or configure writable persistent DATA_DIR for first-run credentials") from exc

def save_admin_credentials(username, password):
    settings_file = os.path.join(DATA_DIR, "panel_settings.json")
    data = {
        "username": username,
        "password": generate_password_hash(password)
    }
    temporary_file = settings_file + ".tmp"
    with open(temporary_file, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=2)
        f.flush()
        os.fsync(f.fileno())
    os.replace(temporary_file, settings_file)
    try:
        os.chmod(settings_file, 0o600)
    except OSError:
        pass
    # Remove the one-time plaintext bootstrap secret after credentials are changed.
    password_file = os.environ.get("ADMIN_PASSWORD_FILE", os.path.join(DATA_DIR, "initial_admin_password.txt"))
    try:
        if os.path.exists(password_file):
            os.remove(password_file)
    except OSError as exc:
        print("Could not remove initial admin password file:", exc)


def login_attempts_remaining(ip_address):
    now = time.time()
    with LOGIN_ATTEMPTS_LOCK:
        attempts = [stamp for stamp in LOGIN_ATTEMPTS.get(ip_address, []) if now - stamp < LOGIN_WINDOW_SECONDS]
        LOGIN_ATTEMPTS[ip_address] = attempts
        return max(0, LOGIN_MAX_ATTEMPTS - len(attempts))


def record_login_failure(ip_address):
    now = time.time()
    with LOGIN_ATTEMPTS_LOCK:
        attempts = [stamp for stamp in LOGIN_ATTEMPTS.get(ip_address, []) if now - stamp < LOGIN_WINDOW_SECONDS]
        attempts.append(now)
        LOGIN_ATTEMPTS[ip_address] = attempts
        return len(attempts) >= LOGIN_MAX_ATTEMPTS


def clear_login_failures(ip_address):
    with LOGIN_ATTEMPTS_LOCK:
        LOGIN_ATTEMPTS.pop(ip_address, None)

def get_all_users():
    conn = get_db()
    c = conn.cursor()
    c.execute("SELECT * FROM users ORDER BY id DESC")
    rows = [dict(r) for r in c.fetchall()]
    conn.close()
    return rows

def is_user_active(user):
    """بررسی فعال بودن کاربر بر اساس ترافیک، زمان و وضعیت کلی"""
    if user["enabled"] == 0:
        return False, "disabled"

    try:
        created_dt = datetime.fromisoformat(user["created_at"])
        elapsed_days = (datetime.now() - created_dt).days
        if elapsed_days >= user["expire_days"]:
            return False, "expired"
    except Exception:
        pass

    used_gb = user["used_bytes"] / (1024 ** 3)
    if user["quota_gb"] > 0 and used_gb >= user["quota_gb"]:
        return False, "limit_exceeded"

    return True, "active"

def enrich_user(u):
    try:
        created_dt = datetime.fromisoformat(u["created_at"])
        elapsed_days = (datetime.now() - created_dt).days
        days_left = max(0, u["expire_days"] - elapsed_days)
    except Exception:
        days_left = u["expire_days"]

    used_gb = round(u["used_bytes"] / (1024 ** 3), 2)
    quota_gb = round(float(u["quota_gb"]), 2)

    if quota_gb > 0:
        percent = min(100, round((used_gb / quota_gb) * 100, 1))
    else:
        percent = 0

    active_state, reason = is_user_active(u)

    u["used_gb"] = used_gb
    u["days_left"] = days_left
    u["percent"] = percent
    u["is_expired"] = days_left <= 0 or reason == "expired"
    u["is_limit_exceeded"] = reason == "limit_exceeded"
    u["is_active"] = active_state
    u["created_date"] = u["created_at"][:10] if u.get("created_at") else ""
    u["is_online"] = is_user_online(u["name"])

    return u

def is_user_online(name):
    last_seen = ONLINE_USERS.get(name, 0)
    return (time.time() - last_seen) < ONLINE_THRESHOLD

def build_xray_config():
    users = get_all_users()
    clients = []

    for u in users:
        # فقط کاربرانی که واقعاً فعال هستند داخل کانفیگ Xray ریخته می‌شوند
        active, _ = is_user_active(u)
        if active:
            clients.append({
                "id": u["uuid"],
                "email": u["name"],
                "level": 0
            })

    if not clients:
        clients.append({
            "id": str(uuid.uuid4()),
            "email": "default_user",
            "level": 0
        })

    config = {
        "log": {
            "loglevel": "warning"
        },
        "stats": {},
        "api": {
            "tag": "api",
            "services": ["StatsService"]
        },
        "policy": {
            "levels": {
                "0": {
                    "statsUserUplink": True,
                    "statsUserDownlink": True
                }
            },
            "system": {
                "statsInboundUplink": True,
                "statsInboundDownlink": True
            }
        },
        "inbounds": [
            {
                "tag": "api",
                "port": XRAY_API_PORT,
                "listen": "127.0.0.1",
                "protocol": "dokodemo-door",
                "settings": {
                    "address": "127.0.0.1"
                }
            },
            {
                "tag": "vless-in",
                "port": XRAY_PORT,
                "listen": "127.0.0.1",
                "protocol": "vless",
                "settings": {
                    "clients": clients,
                    "decryption": "none"
                },
                "streamSettings": {
                    "network": "ws",
                    "security": "none",
                    "wsSettings": {
                        "path": "/ws"
                    }
                }
            }
        ],
        "outbounds": [
            {
                "protocol": "freedom",
                "tag": "direct"
            }
        ],
        "routing": {
            "rules": [
                {
                    "type": "field",
                    "inboundTag": ["api"],
                    "outboundTag": "api"
                }
            ]
        }
    }

    with open(XRAY_CONFIG_PATH, "w", encoding="utf-8") as f:
        json.dump(config, f, indent=2, ensure_ascii=False)

def restart_xray():
    # Flush counters before restarting Xray so controlled restarts do not drop a poll window.
    try:
        if os.path.exists(XRAY_CONFIG_PATH):
            persist_xray_stats()
    except Exception as exc:
        print("Could not flush Xray counters before restart:", exc)
    build_xray_config()
    try:
        subprocess.run(["pkill", "-9", "-f", "xray"], check=False)
        time.sleep(0.5)
    except Exception:
        pass

    try:
        xray_bin = "/usr/local/bin/xray/xray"
        if not os.path.exists(xray_bin):
            xray_bin = "xray"

        subprocess.Popen(
            [xray_bin, "run", "-c", XRAY_CONFIG_PATH],
            stdout=sys.stdout,
            stderr=sys.stderr
        )
    except Exception as e:
        print("Xray start error:", e)

def _query_xray_stats_locked():
    """Read cumulative Xray counters. Caller must hold XRAY_STATS_LOCK."""
    global STATS_SOURCE_LAST_OK, STATS_SOURCE_LAST_ERROR
    stats = {}
    xray_bin = "/usr/local/bin/xray/xray"
    if not os.path.exists(xray_bin):
        xray_bin = shutil.which("xray") or "xray"
    try:
        result = subprocess.run(
            [xray_bin, "api", "statsquery", f"--server=127.0.0.1:{XRAY_API_PORT}",
             "-pattern=user>>>"],
            capture_output=True, text=True, timeout=8
        )
        if result.returncode != 0:
            STATS_SOURCE_LAST_ERROR = (result.stderr or result.stdout or "Xray statsquery failed").strip()[:300]
            return None
        data = json.loads(result.stdout or "{}")
        for item in data.get("stat", []):
            parts = str(item.get("name", "")).split(">>>")
            if len(parts) < 4 or parts[0] != "user":
                continue
            email = parts[1]
            direction = parts[-1].lower()
            if direction not in ("uplink", "downlink"):
                continue
            try:
                amount = max(0, int(item.get("value", 0)))
            except (TypeError, ValueError):
                continue
            bucket = stats.setdefault(email, {"uplink": 0, "downlink": 0})
            bucket[direction] += amount
        STATS_SOURCE_LAST_OK = time.time()
        STATS_SOURCE_LAST_ERROR = ""
        return stats
    except Exception as exc:
        STATS_SOURCE_LAST_ERROR = str(exc)[:300]
        return None


def xray_query_stats():
    """Read cumulative {email: {uplink, downlink}} counters from Xray."""
    with XRAY_STATS_LOCK:
        return _query_xray_stats_locked()


def _apply_xray_stats_locked(stats):
    """Apply counter deltas and snapshots in one SQLite transaction.

    Caller must hold XRAY_STATS_LOCK so older reads cannot overwrite newer
    snapshots. When Xray restarts and a counter drops, the new value is treated
    as the post-restart delta instead of subtracting a negative number.
    """
    conn = get_db()
    c = conn.cursor()
    now = datetime.now().isoformat(timespec="seconds")
    need_restart = False
    try:
        for email, counters in (stats or {}).items():
            current_up = max(0, int(counters.get("uplink", 0)))
            current_down = max(0, int(counters.get("downlink", 0)))
            previous = c.execute(
                "SELECT uplink, downlink FROM xray_stats_snapshot WHERE email=?", (email,)
            ).fetchone()
            previous_up = int(previous["uplink"]) if previous else 0
            previous_down = int(previous["downlink"]) if previous else 0
            delta_up = current_up - previous_up if current_up >= previous_up else current_up
            delta_down = current_down - previous_down if current_down >= previous_down else current_down
            c.execute(
                "INSERT INTO xray_stats_snapshot(email,uplink,downlink,updated_at) VALUES(?,?,?,?) "
                "ON CONFLICT(email) DO UPDATE SET uplink=excluded.uplink, downlink=excluded.downlink, updated_at=excluded.updated_at",
                (email, current_up, current_down, now)
            )
            delta_total = delta_up + delta_down
            if delta_total > 0:
                c.execute(
                    "UPDATE users SET upload_bytes=upload_bytes+?, download_bytes=download_bytes+?, "
                    "used_bytes=used_bytes+?, stats_updated_at=? WHERE name=?",
                    (delta_up, delta_down, delta_total, now, email)
                )
                if c.rowcount:
                    ONLINE_USERS[email] = time.time()
                    row = c.execute(
                        "SELECT quota_gb, used_bytes, enabled, created_at, expire_days "
                        "FROM users WHERE name=?", (email,)
                    ).fetchone()
                    if row and row["enabled"] == 1:
                        active, reason = is_user_active(dict(row))
                        if not active:
                            need_restart = True
                            print(f"[QUOTA/TIME] User '{email}' reached {reason}; disabling in Xray.")
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()
    return need_restart


def persist_xray_stats():
    """Persist pending deltas before a controlled Xray restart."""
    with XRAY_STATS_LOCK:
        stats = _query_xray_stats_locked()
        if stats is None:
            return
        _apply_xray_stats_locked(stats)


def xray_reset_user_stats(user_email):
    """Move one user's cumulative Xray baseline before resetting panel usage."""
    with XRAY_STATS_LOCK:
        stats = _query_xray_stats_locked()
        if stats is None:
            return
        counters = stats.get(user_email, {"uplink": 0, "downlink": 0})
        conn = get_db()
        conn.execute(
            "INSERT INTO xray_stats_snapshot(email,uplink,downlink,updated_at) VALUES(?,?,?,?) "
            "ON CONFLICT(email) DO UPDATE SET uplink=excluded.uplink, downlink=excluded.downlink, updated_at=excluded.updated_at",
            (user_email, int(counters.get("uplink", 0)), int(counters.get("downlink", 0)), datetime.now().isoformat(timespec="seconds"))
        )
        conn.commit()
        conn.close()


def stats_collector():
    """Persist actual cumulative Xray traffic every N seconds."""
    while True:
        time.sleep(STATS_POLL_SECONDS)
        try:
            with XRAY_STATS_LOCK:
                stats = _query_xray_stats_locked()
                need_restart = _apply_xray_stats_locked(stats) if stats is not None else False
            if need_restart:
                restart_xray()
        except Exception as exc:
            print("Stats collector error:", exc)

def start_stats_collector():
    t = threading.Thread(target=stats_collector, daemon=True, name="finevpn-stats")
    t.start()

def start_nginx():
    port = os.environ.get("PORT", "8080")

    nginx_conf = f"""
pid /run/nginx.pid;
error_log /dev/stderr warn;
events {{
    worker_connections 1024;
}}
http {{
    access_log /dev/stdout;
    include /etc/nginx/mime.types;
    default_type application/octet-stream;
    sendfile on;
    keepalive_timeout 65;
    map $http_upgrade $connection_upgrade {{
        default upgrade;
        '' close;
    }}
    map $http_x_forwarded_proto $forwarded_proto {{
        default $http_x_forwarded_proto;
        '' $scheme;
    }}
    map $http_x_forwarded_host $forwarded_host {{
        default $http_x_forwarded_host;
        '' $host;
    }}
    server {{
        listen {port};
        server_name _;
        location ~ ^/ws {{
            proxy_redirect off;
            rewrite ^/ws.*$ /ws break;
            proxy_pass http://127.0.0.1:{XRAY_PORT};
            proxy_http_version 1.1;
            proxy_set_header Upgrade $http_upgrade;
            proxy_set_header Connection $connection_upgrade;
            proxy_set_header Host $forwarded_host;
            proxy_set_header X-Real-IP $remote_addr;
            proxy_set_header X-Forwarded-For $proxy_add_x_forwarded_for;
            proxy_read_timeout 86400s;
            proxy_send_timeout 86400s;
        }}
        location / {{
            proxy_pass http://127.0.0.1:{FLASK_PORT};
            proxy_set_header Host $forwarded_host;
            proxy_set_header X-Real-IP $remote_addr;
            proxy_set_header X-Forwarded-For $proxy_add_x_forwarded_for;
            proxy_set_header X-Forwarded-Proto $forwarded_proto;
        }}
    }}
}}
"""

    with open(NGINX_CONFIG_PATH, "w", encoding="utf-8") as f:
        f.write(nginx_conf)

    try:
        subprocess.run(["pkill", "-9", "-f", "nginx"], check=False)
        time.sleep(0.3)
    except Exception:
        pass

    subprocess.Popen([
        "nginx",
        "-c",
        os.path.abspath(NGINX_CONFIG_PATH),
        "-g",
        "daemon off;"
    ])

def get_vpn_endpoint(host_hint):
    """Resolve the externally reachable endpoint used in generated VLESS links."""
    raw_host = (os.environ.get("VPN_HOST") or host_hint or "").strip()
    if not raw_host:
        raise RuntimeError("VPN_HOST or a public request host is required")
    parsed = urllib.parse.urlsplit("//" + raw_host)
    endpoint_host = parsed.hostname or raw_host.split(":", 1)[0]
    try:
        endpoint_port = int(os.environ.get("VPN_PORT", "443"))
    except ValueError as exc:
        raise RuntimeError("VPN_PORT must be an integer") from exc
    if not (1 <= endpoint_port <= 65535):
        raise RuntimeError("VPN_PORT must be between 1 and 65535")
    tls_enabled = os.environ.get("VPN_TLS", "1").strip().lower() not in ("0", "false", "no", "off")
    return endpoint_host, endpoint_port, tls_enabled


def get_public_base_url():
    """Return the public origin; HTTPS is mandatory unless local HTTP is explicitly enabled."""
    allow_http = os.environ.get("ALLOW_HTTP_PUBLIC_URL", "0").strip().lower() in ("1", "true", "yes")
    configured = os.environ.get("PUBLIC_BASE_URL", "").strip().rstrip("/")
    if configured:
        parsed = urllib.parse.urlsplit(configured)
        if parsed.scheme not in ("http", "https") or not parsed.netloc:
            raise RuntimeError("PUBLIC_BASE_URL must be a full http(s) URL")
        if parsed.scheme != "https" and not allow_http:
            raise RuntimeError("PUBLIC_BASE_URL must use https://; set ALLOW_HTTP_PUBLIC_URL=1 only for local development")
        return configured
    host = request.headers.get("X-Forwarded-Host") or request.host
    proto = request.headers.get("X-Forwarded-Proto", request.scheme).split(",", 1)[0].strip().lower()
    if proto not in ("http", "https"):
        proto = "https"
    # Do not accidentally publish insecure HTTP subscription URLs behind an edge proxy.
    if proto != "https" and not allow_http:
        proto = "https"
    return f"{proto}://{host}".rstrip("/")


def make_all_vless_configs(user, host):
    """Create the actual configured VLESS/WebSocket endpoint, not fake variants."""
    endpoint_host, endpoint_port, tls_enabled = get_vpn_endpoint(host)
    user_uuid = str(user["uuid"])
    remark = urllib.parse.quote(f"FineVPN | {user.get('name', 'User')} | اصلی", safe="")
    params = {
        "type": "ws",
        "encryption": "none",
        "path": f"/ws/{user_uuid}",
        "host": endpoint_host,
    }
    if tls_enabled:
        params.update({"security": "tls", "sni": endpoint_host, "fp": "chrome", "alpn": "http/1.1"})
    else:
        params["security"] = "none"
    query = urllib.parse.urlencode(params, quote_via=urllib.parse.quote)
    config = f"vless://{user_uuid}@{endpoint_host}:{endpoint_port}?{query}#{remark}"
    return [{
        "title": "FineVPN · اتصال اصلی",
        "desc": "VLESS over WebSocket" + (" + TLS" if tls_enabled else " (بدون TLS)"),
        "tag": "VLESS / WS / " + ("TLS" if tls_enabled else "TCP"),
        "config": config,
    }]


def make_fake_config(reason, user, host):
    """Expired/disabled subscriptions must not receive fabricated working-looking nodes."""
    return []

FINEVPN_TITLE = "𝑭𝒊𝒏𝒆𝑽𝑷𝑵"
FINEVPN_LOGO_URL = "https://i.ibb.co/23qKBjNv/copilot-image-1793563203439.png"
FINEVPN_VERSION = "ᵛ¹·⁰"
FINEVPN_PROVIDER = "مالک و ارائه‌دهنده: مـحـمـدصـادق افغان"
FINEVPN_SUPPORT_URL = "https://t.me/sadiq_AFG1"
FINEVPN_ANNOUNCEMENT = "مالک: مـحـمـدصـادق افغان | ارائه‌دهنده: مـحـمـدصـادق افغان | پشتیبانی: @sadiq_AFG1 | نسخه: ᵛ¹·⁰"


@app.context_processor
def inject_finevpn_brand():
    """Expose one canonical brand identity and the owner-provided logo to every page."""
    local_logo = Path(app.root_path) / "static" / "finevpn-logo-original.png"
    return {
        "finevpn_logo_url": "/static/finevpn-logo-original.png" if local_logo.is_file() else FINEVPN_LOGO_URL,
        "finevpn_title": FINEVPN_TITLE,
        "finevpn_version": FINEVPN_VERSION,
        "finevpn_owner": "مـحـمـدصـادق افغان",
        "finevpn_support": "@sadiq_AFG1",
    }


def subscription_expire_timestamp(user):
    try:
        created_dt = datetime.fromisoformat(user["created_at"])
        expire_dt = created_dt + timedelta(days=int(user["expire_days"]))
        return int(expire_dt.timestamp())
    except Exception:
        return 0


def get_subscription_header(user):
    """V2Box/Hiddify standard traffic metadata in bytes and Unix seconds."""
    upload = max(0, int(user.get("upload_bytes", 0) or 0))
    download = max(0, int(user.get("download_bytes", 0) or 0))
    total = max(0, int(float(user.get("quota_gb", 0) or 0) * (1024 ** 3)))
    expire_ts = subscription_expire_timestamp(user)
    return f"upload={upload}; download={download}; total={total}; expire={expire_ts}"


def add_subscription_headers(response, user, web_page_url=None):
    """Attach headers documented by Hiddify and V2Box subscription clients."""
    title = f"{FINEVPN_TITLE} {FINEVPN_VERSION}"
    title_b64 = base64.b64encode(title.encode("utf-8")).decode("ascii")
    announcement_b64 = base64.b64encode(FINEVPN_ANNOUNCEMENT.encode("utf-8")).decode("ascii")
    response.headers["Subscription-Userinfo"] = get_subscription_header(user)
    response.headers["Profile-Title"] = f"base64:{title_b64}"
    response.headers["profile-update-interval"] = "12"
    response.headers["support-url"] = FINEVPN_SUPPORT_URL
    response.headers["profile-web-page-url"] = web_page_url or FINEVPN_SUPPORT_URL
    response.headers["announce"] = f"base64:{announcement_b64}"
    response.headers["Cache-Control"] = "no-store, max-age=0"
    response.headers["Pragma"] = "no-cache"
    return response


def subscription_payload(user, host, subscription_url):
    """Structured API, backed by SQLite counters populated from Xray StatsService."""
    user = dict(user)
    active, reason = is_user_active(user)
    configs = make_all_vless_configs(user, host) if active else []
    upload_bytes = max(0, int(user.get("upload_bytes", 0) or 0))
    download_bytes = max(0, int(user.get("download_bytes", 0) or 0))
    used_bytes = max(0, int(user.get("used_bytes", upload_bytes + download_bytes) or 0))
    total_bytes = max(0, int(float(user.get("quota_gb", 0) or 0) * (1024 ** 3)))
    remaining_bytes = max(0, total_bytes - used_bytes)
    expire_ts = subscription_expire_timestamp(user)
    try:
        expires = datetime.fromisoformat(user["created_at"]) + timedelta(days=int(user["expire_days"]))
        days_left = max(0, (expires - datetime.now()).days)
    except Exception:
        days_left = max(0, int(user.get("expire_days", 0)))
    collector_online = bool(STATS_SOURCE_LAST_OK and (time.time() - STATS_SOURCE_LAST_OK) <= 45)
    return {
        "name": FINEVPN_TITLE,
        "version": FINEVPN_VERSION,
        "owner": "مـحـمـدصـادق افغان",
        "provider": "مـحـمـدصـادق افغان",
        "version_display": "ᵛ¹·⁰",
        "support_url": FINEVPN_SUPPORT_URL,
        "support": "@sadiq_AFG1",
        "announcement": FINEVPN_ANNOUNCEMENT,
        "subscription_url": subscription_url,
        "update_interval_hours": 12,
        "status": "active" if active else reason,
        "is_active": active,
        "stats_source": "xray" if collector_online else "unavailable",
        "stats_source_last_ok": int(STATS_SOURCE_LAST_OK) if STATS_SOURCE_LAST_OK else None,
        "stats_updated_at": user.get("stats_updated_at"),
        "traffic": {
            "upload_bytes": upload_bytes,
            "download_bytes": download_bytes,
            "used_bytes": used_bytes,
            "total_bytes": total_bytes,
            "remaining_bytes": remaining_bytes,
            "upload_gb": round(upload_bytes / (1024 ** 3), 4),
            "download_gb": round(download_bytes / (1024 ** 3), 4),
            "used_gb": round(used_bytes / (1024 ** 3), 4),
            "total_gb": round(total_bytes / (1024 ** 3), 4),
            "remaining_gb": round(remaining_bytes / (1024 ** 3), 4),
            "used_percent": min(100, round((used_bytes / total_bytes) * 100, 2)) if total_bytes else 0,
            "expire_timestamp": expire_ts,
            "days_remaining": days_left
        },
        "configs": [item["config"] for item in configs]
    }

def process_is_running(needle):
    """Linux process probe without requiring psutil."""
    proc_root = Path("/proc")
    if not proc_root.exists():
        return False
    try:
        for entry in proc_root.iterdir():
            if not entry.name.isdigit():
                continue
            try:
                cmdline = (entry / "cmdline").read_bytes().replace(b"\x00", b" ").decode("utf-8", "ignore")
                if needle in cmdline and "grep" not in cmdline:
                    return True
            except (OSError, PermissionError):
                continue
    except OSError:
        return False
    return False


def get_system_metrics():
    """Return real host metrics where Linux exposes them; unavailable values stay null."""
    memory = {"total_bytes": None, "available_bytes": None, "used_percent": None}
    try:
        values = {}
        for line in Path("/proc/meminfo").read_text().splitlines():
            key, value = line.split(":", 1)
            number = int(value.strip().split()[0]) * 1024
            values[key] = number
        total = values.get("MemTotal")
        available = values.get("MemAvailable", values.get("MemFree"))
        if total:
            memory = {
                "total_bytes": total,
                "available_bytes": available,
                "used_percent": round((1 - (available or 0) / total) * 100, 1),
            }
    except Exception:
        pass

    try:
        disk = shutil.disk_usage(DATA_DIR)
        disk_data = {"total_bytes": disk.total, "free_bytes": disk.free,
                     "used_percent": round((disk.used / disk.total) * 100, 1) if disk.total else 0}
    except Exception:
        disk_data = {"total_bytes": None, "free_bytes": None, "used_percent": None}

    try:
        load_1m = round(os.getloadavg()[0], 2)
    except (AttributeError, OSError):
        load_1m = None

    try:
        uptime_seconds = int(float(Path("/proc/uptime").read_text().split()[0]))
    except Exception:
        uptime_seconds = None

    return {
        "platform": platform.system(),
        "cpu_load_1m": load_1m,
        "memory": memory,
        "disk": disk_data,
        "uptime_seconds": uptime_seconds,
        "xray_running": process_is_running("xray run"),
        "nginx_running": process_is_running("nginx -c"),
        "stats_source": "xray" if STATS_SOURCE_LAST_OK and time.time() - STATS_SOURCE_LAST_OK <= 45 else "unavailable",
        "stats_last_ok": int(STATS_SOURCE_LAST_OK) if STATS_SOURCE_LAST_OK else None,
    }


@app.route("/api/server_status")
def api_server_status():
    if "admin" not in session:
        return jsonify({"status": "error", "message": "unauthorized"}), 401
    data = get_system_metrics()
    data["status"] = "ok" if data["nginx_running"] else "degraded"
    response = jsonify(data)
    response.headers["Cache-Control"] = "no-store, max-age=0"
    return response


@app.route("/healthz")
def healthz():
    """Simple platform health endpoint; no private data is exposed."""
    try:
        conn = get_db()
        conn.execute("SELECT 1")
        conn.close()
        return jsonify({"status": "ok", "service": "FineVPN", "version": FINEVPN_VERSION}), 200
    except Exception:
        return jsonify({"status": "error", "service": "FineVPN"}), 503


@app.route("/")
def home():
    if "admin" not in session:
        return redirect(url_for("login"))
    return redirect(url_for("dashboard"))

@app.route("/login", methods=["GET", "POST"])
def login():
    if request.method == "POST":
        client_ip = str(request.remote_addr or "unknown")[:80]
        if login_attempts_remaining(client_ip) <= 0:
            return render_template("login.html", error="تلاش‌های ورود بیش از حد است؛ ۱۵ دقیقه بعد دوباره امتحان کنید."), 429

        username = request.form.get("username", "").strip()
        password = request.form.get("password", "")
        current_username, current_password = get_admin_credentials()

        is_hashed = current_password.startswith(("pbkdf2:", "scrypt:"))
        password_ok = check_password_hash(current_password, password) if is_hashed else password == current_password
        if username == current_username and password_ok:
            clear_login_failures(client_ip)
            # Migrate legacy plaintext settings to a password hash after a successful login.
            if not is_hashed and not os.environ.get("ADMIN_PASS"):
                save_admin_credentials(current_username, current_password)
            session.clear()
            session.permanent = True
            session["admin"] = True
            audit_event("login_success", current_username, "Admin login succeeded")
            return redirect(url_for("dashboard"))

        blocked = record_login_failure(client_ip)
        audit_event("login_failed", username or "unknown", "Invalid admin credentials")
        message = "تلاش‌های ورود بیش از حد است؛ ۱۵ دقیقه بعد دوباره امتحان کنید." if blocked else "نام کاربری یا رمز عبور اشتباه است!"
        return render_template("login.html", error=message), (429 if blocked else 200)

    return render_template("login.html", error=None)

@app.route("/guide")
def guide():
    if "admin" not in session:
        return redirect(url_for("login"))
    return render_template("guide.html")

@app.route("/license")
def license_page():
    return render_template("license.html")

@app.route("/admin/audit")
def admin_audit():
    if "admin" not in session:
        return redirect(url_for("login"))
    conn = get_db()
    rows = conn.execute(
        "SELECT created_at, action, target, details, ip_address FROM audit_logs ORDER BY id DESC LIMIT 200"
    ).fetchall()
    conn.close()
    return render_template("audit.html", events=[dict(row) for row in rows])


@app.route("/admin/export-users.csv")
def export_users_csv():
    if "admin" not in session:
        return redirect(url_for("login"))
    users = get_all_users()
    output = io.StringIO()
    output.write("\ufeff")
    writer = csv.writer(output)
    writer.writerow(["name", "uuid", "enabled", "quota_gb", "upload_bytes", "download_bytes", "used_bytes", "expire_days", "created_at"])
    for user in users:
        writer.writerow([user.get("name"), user.get("uuid"), user.get("enabled"), user.get("quota_gb"),
                         user.get("upload_bytes", 0), user.get("download_bytes", 0), user.get("used_bytes", 0),
                         user.get("expire_days"), user.get("created_at")])
    audit_event("users_csv_export", "users", f"Exported {len(users)} user rows")
    response = Response(output.getvalue(), mimetype="text/csv; charset=utf-8")
    response.headers["Content-Disposition"] = "attachment; filename=finevpn-users.csv"
    response.headers["Cache-Control"] = "no-store"
    return response


@app.route("/admin/backup")
def admin_backup():
    if "admin" not in session:
        return redirect(url_for("login"))
    archive_buffer = io.BytesIO()
    with tempfile.TemporaryDirectory(prefix="finevpn-backup-") as temp_dir:
        snapshot_path = Path(temp_dir) / "users.db"
        source = sqlite3.connect(DB_PATH)
        target = sqlite3.connect(str(snapshot_path))
        try:
            source.backup(target)
        finally:
            target.close()
            source.close()
        with zipfile.ZipFile(archive_buffer, "w", compression=zipfile.ZIP_DEFLATED) as archive:
            archive.write(snapshot_path, "users.db")
            for filename in ("xray_config.json", "panel_settings.json", "instance_secret.key", "initial_admin_password.txt"):
                file_path = Path(DATA_DIR) / filename
                if file_path.is_file():
                    archive.write(file_path, filename)
            archive.writestr("BACKUP-INFO.txt", (
                "FineVPN full backup. Treat this archive as highly sensitive: it contains user UUIDs, "
                "admin settings and possibly Telegram credentials. Store it encrypted and never upload it publicly.\n"
                "Restore by placing the data files into the configured DATA_DIR while the service is stopped.\n"
            ))
    archive_buffer.seek(0)
    audit_event("backup_download", "FineVPN", "Admin downloaded a full data backup")
    return send_file(
        archive_buffer, mimetype="application/zip", as_attachment=True,
        download_name=f"finevpn-backup-{datetime.now().strftime('%Y%m%d-%H%M%S')}.zip"
    )


@app.route("/logout")
def logout():
    if "admin" in session:
        audit_event("logout", "Admin", "Admin session ended")
    session.pop("admin", None)
    return redirect(url_for("login"))

@app.route("/dashboard")
def dashboard():
    if "admin" not in session:
        return redirect(url_for("login"))

    users = get_all_users()

    total_gb = sum(u["quota_gb"] for u in users)
    total_used = sum(u["used_bytes"] for u in users) / (1024 ** 3)
    total_upload = sum(u.get("upload_bytes", 0) for u in users) / (1024 ** 3)
    total_download = sum(u.get("download_bytes", 0) for u in users) / (1024 ** 3)
    active_count = sum(1 for u in users if is_user_active(u)[0])

    return render_template(
        "dashboard.html",
        users=users,
        total_users=len(users),
        active_users=active_count,
        total_gb=round(total_gb, 2),
        total_used=round(total_used, 2),
        total_upload=round(total_upload, 3),
        total_download=round(total_download, 3),
    )

@app.route("/users")
def users_page():
    if "admin" not in session:
        return redirect(url_for("login"))

    raw_users = get_all_users()
    users = [enrich_user(u) for u in raw_users]

    total_gb = sum(u["quota_gb"] for u in raw_users)
    total_used = sum(u["used_bytes"] for u in raw_users) / (1024 ** 3)
    active_count = sum(1 for u in users if u["is_active"])
    disabled_count = sum(1 for u in users if u["enabled"] == 0)
    expired_count = sum(1 for u in users if u["is_expired"] or u["is_limit_exceeded"])
    online_count = sum(1 for u in users if u["is_online"])

    return render_template(
        "users.html",
        users=users,
        total_users=len(users),
        active_users=active_count,
        disabled_users=disabled_count,
        expired_users=expired_count,
        online_users=online_count,
        total_gb=round(total_gb, 2),
        total_used=round(total_used, 2)
    )

@app.route("/api/online_users")
def api_online_users():
    if "admin" not in session:
        return jsonify({"status": "error"}), 401

    raw_users = get_all_users()
    online = []

    for u in raw_users:
        if is_user_online(u["name"]):
            last_seen = ONLINE_USERS.get(u["name"], 0)
            seconds_ago = int(time.time() - last_seen)

            online.append({
                "id": u["id"],
                "name": u["name"],
                "used_gb": round(u["used_bytes"] / (1024 ** 3), 2),
                "quota_gb": u["quota_gb"],
                "seconds_ago": seconds_ago
            })

    return jsonify({
        "status": "success",
        "count": len(online),
        "users": online
    })

@app.route("/settings")
def settings():
    if "admin" not in session:
        return redirect(url_for("login"))

    username, _ = get_admin_credentials()
    tg_token = get_setting("telegram_token", "")
    tg_admin_id = get_setting("telegram_admin_id", "")

    return render_template(
        "settings.html",
        current_username=username,
        telegram_token=tg_token,
        telegram_admin_id=tg_admin_id
    )

@app.route("/api/settings", methods=["POST"])
def update_settings():
    if "admin" not in session:
        return jsonify({"status": "error", "message": "دسترسی غیرمجاز"}), 401

    data = request.get_json(silent=True) or {}
    action = data.get("action", "")

    if action == "telegram":
        tg_token = data.get("telegram_token", "").strip()
        tg_admin_id = data.get("telegram_admin_id", "").strip()

        try:
            set_setting("telegram_token", tg_token)
            set_setting("telegram_admin_id", tg_admin_id)
            audit_event("telegram_settings_updated", "Telegram bot", "Bot settings updated; values omitted")
            return jsonify({"status": "success", "message": "تنظیمات ربات تلگرام با موفقیت ثبت شد"})
        except Exception as e:
            return jsonify({"status": "error", "message": str(e)}), 500

    elif action == "security":
        new_username = data.get("username", "").strip()
        new_password = data.get("password", "")
        current_password = data.get("current_password", "")

        if not new_username:
            return jsonify({"status": "error", "message": "نام کاربری جدید الزامی است"}), 400

        if not new_password:
            return jsonify({"status": "error", "message": "رمز عبور جدید الزامی است"}), 400

        username, password = get_admin_credentials()

        current_password_ok = (check_password_hash(password, current_password)
                               if password.startswith("pbkdf2:") or password.startswith("scrypt:")
                               else current_password == password)
        if not current_password_ok:
            return jsonify({"status": "error", "message": "رمز عبور فعلی اشتباه است"}), 400

        if len(new_username) < 3:
            return jsonify({"status": "error", "message": "نام کاربری حداقل باید ۳ کاراکتر باشد"}), 400

        if len(new_password) < 12:
            return jsonify({"status": "error", "message": "رمز عبور جدید باید حداقل ۱۲ کاراکتر باشد"}), 400

        try:
            save_admin_credentials(new_username, new_password)
            audit_event("admin_credentials_changed", new_username, "Admin login credentials updated")
            session.pop("admin", None)
            return jsonify({"status": "success", "message": "اطلاعات ورود تغییر کرد"})
        except Exception as e:
            return jsonify({"status": "error", "message": str(e)}), 500

    return jsonify({"status": "error", "message": "درخواست نامعتبر"}), 400

@app.route("/api/add_user", methods=["POST"])
def add_user():
    if "admin" not in session:
        return jsonify({"status": "error", "message": "دسترسی غیرمجاز"}), 401

    data = request.json or {}

    name = data.get("name", "").strip()

    try:
        quota = float(data.get("quota", 30))
        days = int(data.get("days", 30))
    except Exception:
        return jsonify({"status": "error", "message": "حجم یا تعداد روز نامعتبر است"}), 400

    if not name:
        return jsonify({"status": "error", "message": "نام کاربر الزامی است"}), 400

    if quota <= 0:
        return jsonify({"status": "error", "message": "حجم باید بیشتر از صفر باشد"}), 400

    if days <= 0:
        return jsonify({"status": "error", "message": "تعداد روز باید بیشتر از صفر باشد"}), 400

    user_uuid = str(uuid.uuid4())

    try:
        conn = get_db()
        c = conn.cursor()

        c.execute(
            """
            INSERT INTO users
            (name, uuid, quota_gb, expire_days, created_at)
            VALUES (?, ?, ?, ?, ?)
            """,
            (name, user_uuid, quota, days, datetime.now().isoformat())
        )

        conn.commit()
        conn.close()

        audit_event("user_created", name, f"quota_gb={quota}; expire_days={days}")
        restart_xray()

        return jsonify({"status": "success", "message": "کاربر با موفقیت ساخته شد"})

    except sqlite3.IntegrityError:
        return jsonify({"status": "error", "message": "این نام کاربری قبلاً وجود دارد"}), 400
    except Exception as e:
        return jsonify({"status": "error", "message": str(e)}), 500

@app.route("/api/edit_user/<int:user_id>", methods=["POST"])
def edit_user(user_id):
    if "admin" not in session:
        return jsonify({"status": "error"}), 401

    data = request.get_json(silent=True) or {}

    try:
        new_quota = float(data.get("quota_gb", 0))
        new_days = int(data.get("expire_days", 0))
    except Exception:
        return jsonify({"status": "error", "message": "مقادیر نامعتبر"}), 400

    if new_quota <= 0 or new_days <= 0:
        return jsonify({"status": "error", "message": "حجم و روز باید بیشتر از صفر باشند"}), 400

    try:
        conn = get_db()
        c = conn.cursor()
        existing = c.execute("SELECT name FROM users WHERE id=?", (user_id,)).fetchone()

        c.execute(
            "UPDATE users SET quota_gb=?, expire_days=? WHERE id=?",
            (new_quota, new_days, user_id)
        )

        conn.commit()
        conn.close()

        audit_event("user_updated", existing["name"] if existing else str(user_id), f"quota_gb={new_quota}; expire_days={new_days}")
        # بازسازی هسته چون امکان دارد کاربر ویرایش‌شده تمدید حجم شده باشد و باید دوباره فعال شود
        restart_xray()

        return jsonify({"status": "success", "message": "کاربر با موفقیت ویرایش شد"})

    except Exception as e:
        return jsonify({"status": "error", "message": str(e)}), 500

@app.route("/api/reset_user/<int:user_id>", methods=["POST"])
def reset_user(user_id):
    if "admin" not in session:
        return jsonify({"status": "error"}), 401

    try:
        conn = get_db()
        c = conn.cursor()

        c.execute("SELECT name FROM users WHERE id=?", (user_id,))
        row = c.fetchone()

        if row:
            xray_reset_user_stats(row["name"])

        c.execute(
            "UPDATE users SET used_bytes=0, upload_bytes=0, download_bytes=0, stats_updated_at=?, created_at=? WHERE id=?",
            (None, datetime.now().isoformat(), user_id)
        )

        conn.commit()
        conn.close()

        audit_event("user_traffic_reset", row["name"] if row else str(user_id), "Traffic counters reset")
        # بازسازی فایل کانفیگ برای فعال شدن مجدد کاربر قطع شده در Xray
        restart_xray()

        return jsonify({"status": "success", "message": "ترافیک کاربر صفر شد"})

    except Exception as e:
        return jsonify({"status": "error", "message": str(e)}), 500

@app.route("/api/delete_user/<int:user_id>", methods=["POST"])
def delete_user(user_id):
    if "admin" not in session:
        return jsonify({"status": "error"}), 401

    conn = get_db()
    c = conn.cursor()
    existing = c.execute("SELECT name FROM users WHERE id=?", (user_id,)).fetchone()

    c.execute("DELETE FROM users WHERE id=?", (user_id,))

    conn.commit()
    conn.close()

    audit_event("user_deleted", existing["name"] if existing else str(user_id), "User deleted")
    restart_xray()

    return jsonify({"status": "success", "message": "کاربر با موفقیت حذف شد"})

@app.route("/api/toggle_user/<int:user_id>", methods=["POST"])
def toggle_user(user_id):
    if "admin" not in session:
        return jsonify({"status": "error"}), 401

    conn = get_db()
    c = conn.cursor()

    c.execute("SELECT enabled, name FROM users WHERE id=?", (user_id,))

    row = c.fetchone()

    if not row:
        conn.close()
        return jsonify({"status": "error", "message": "کاربر یافت نشد"}), 404

    new_val = 0 if row[0] == 1 else 1

    c.execute("UPDATE users SET enabled=? WHERE id=?", (new_val, user_id))

    conn.commit()
    conn.close()

    audit_event("user_toggled", row["name"], "enabled=" + str(new_val))
    restart_xray()

    return jsonify({"status": "success", "new_state": new_val})

@app.route("/api/user_config/<int:user_id>")
def user_config(user_id):
    if "admin" not in session:
        return jsonify({"status": "error"}), 401

    conn = get_db()
    c = conn.cursor()

    c.execute("SELECT * FROM users WHERE id=?", (user_id,))
    user = c.fetchone()

    conn.close()

    if not user:
        return jsonify({"status": "error", "message": "کاربر یافت نشد"}), 404

    host = get_vpn_endpoint(request.host)[0]

    configs = make_all_vless_configs(dict(user), host)

    sub_link = f"{get_public_base_url()}/sub/{user['uuid']}"

    return jsonify({
        "status": "success",
        "configs": configs,
        "sub": sub_link,
        "user": dict(user)
    })

@app.route("/api/sub/<user_uuid>")
def subscription_api(user_uuid):
    """FineVPN JSON API; UUID acts as a private per-user subscription token."""
    conn = get_db()
    c = conn.cursor()
    c.execute("SELECT * FROM users WHERE uuid=?", (user_uuid,))
    user = c.fetchone()
    conn.close()
    if not user:
        return jsonify({"error": "subscription_not_found"}), 404
    canonical_url = f"{get_public_base_url()}/sub/{user_uuid}"
    host = get_vpn_endpoint(request.host)[0]
    payload = subscription_payload(dict(user), host, canonical_url)
    response = jsonify(payload)
    return add_subscription_headers(response, dict(user), canonical_url)


@app.route("/api/subscription-status/<user_uuid>")
def subscription_status_api(user_uuid):
    """Small no-cache endpoint polled by the subscriber page for live counters."""
    conn = get_db()
    row = conn.execute("SELECT * FROM users WHERE uuid=?", (user_uuid,)).fetchone()
    conn.close()
    if not row:
        return jsonify({"error": "subscription_not_found"}), 404
    payload = subscription_payload(dict(row), get_vpn_endpoint(request.host)[0], f"{get_public_base_url()}/sub/{user_uuid}")
    response = jsonify({
        "status": payload["status"],
        "is_active": payload["is_active"],
        "stats_source": payload["stats_source"],
        "stats_source_last_ok": payload["stats_source_last_ok"],
        "stats_updated_at": payload["stats_updated_at"],
        "traffic": payload["traffic"],
        "server_time": int(time.time()),
    })
    response.headers["Cache-Control"] = "no-store, max-age=0"
    return response


@app.route("/sub/<user_uuid>")
def subscription(user_uuid):
    conn = get_db()
    c = conn.cursor()

    c.execute("SELECT * FROM users WHERE uuid=?", (user_uuid,))
    user = c.fetchone()

    conn.close()

    # اگر کاربر اصلاً در دیتابیس نبود ارور می‌دهد
    if not user:
        return ("User not found", 404)

    user_dict = dict(user)
    ua = request.headers.get("User-Agent", "").lower()

    client_keywords = [
        "v2ray", "clash", "sing-box", "hiddify",
        "nekobox", "streisand", "foxray", "shadowrocket", "v2box"
    ]

    accept_header = request.headers.get("Accept", "").lower()
    force_raw = request.args.get("format", "").lower() in ("raw", "base64", "text")
    is_client = force_raw or any(k in ua for k in client_keywords) or ("text/plain" in accept_header and "text/html" not in accept_header)
    host = get_vpn_endpoint(request.host)[0]
    public_sub_url = f"{get_public_base_url()}/sub/{user_uuid}"

    # بررسی وضعیت واقعی ترافیک و اعتبار کاربر
    active, reason = is_user_active(user_dict)

    if active:
        all_configs = make_all_vless_configs(user_dict, host)
    else:
        # اگر حجم کاربر تمام شده باشد، به جای کانفیگ های واقعی، کانفیگ اطلاع رسانی ارسال می شود
        all_configs = make_fake_config(reason, user_dict, host)

    # قالب متناسب با کلاینت های فیلترشکن (ارسال هدر مانیتورینگ حجم و سابسکریپشن)
    if is_client:
        raw_text = "\n".join(item["config"] for item in all_configs)
        encoded = base64.b64encode(raw_text.encode()).decode()
        
        resp = Response(encoded, mimetype="text/plain")
        return add_subscription_headers(resp, user_dict, public_sub_url)

    # قالب مشاهده در مرورگر (وب سایت سابسکریپشن)
    created_dt = datetime.fromisoformat(user_dict["created_at"])
    elapsed_days = (datetime.now() - created_dt).days
    days_left = max(0, user_dict["expire_days"] - elapsed_days)

    used_gb = round(user_dict["used_bytes"] / (1024 ** 3), 3)
    upload_gb = round(user_dict.get("upload_bytes", 0) / (1024 ** 3), 4)
    download_gb = round(user_dict.get("download_bytes", 0) / (1024 ** 3), 4)
    remaining_gb = max(0.0, round(user_dict["quota_gb"] - used_gb, 3))

    percent = min(100, (used_gb / user_dict["quota_gb"] * 100)) if user_dict["quota_gb"] > 0 else 0

    raw_text = "\n".join(item["config"] for item in all_configs)
    encoded_sub = base64.b64encode(raw_text.encode()).decode()

    resp = Response(render_template(
        "subscription.html",
        user_name=user_dict["name"],
        used_gb=used_gb,
        quota_gb=user_dict["quota_gb"],
        remaining_gb=remaining_gb,
        days_left=days_left,
        percent=round(percent, 1),
        configs=all_configs,
        sub_raw=encoded_sub,
        sub_url=public_sub_url,
        upload_gb=upload_gb,
        download_gb=download_gb,
        status_label="فعال" if active else ("حجم تمام شده" if reason == "limit_exceeded" else "منقضی" if reason == "expired" else "غیرفعال"),
        is_active=active,
        stats_api_url=f"{get_public_base_url()}/api/subscription-status/{user_uuid}",
        v2box_import_url=("v2box://install-sub?url=" + urllib.parse.quote(public_sub_url, safe="") + "#FineVPN"),
    ))
    return add_subscription_headers(resp, user_dict, public_sub_url)

def run_telegram_bot_thread():
    if not telebot:
        print("[Telegram Bot] telebot module not found. Skipping bot launch.")
        return

    while True:
        try:
            tg_token = get_setting("telegram_token", "").strip()
            tg_admin_id = get_setting("telegram_admin_id", "").strip()

            if not tg_token:
                time.sleep(10)
                continue

            bot = telebot.TeleBot(tg_token)

            @bot.message_handler(commands=['start'])
            def cmd_start(message):
                chat_id = str(message.chat.id)
                if chat_id == tg_admin_id:
                    markup = telebot.types.ReplyKeyboardMarkup(row_width=2, resize_keyboard=True)
                    btn_status = telebot.types.KeyboardButton('📊 وضعیت پنل')
                    btn_users = telebot.types.KeyboardButton('👥 لیست کاربران')
                    markup.add(btn_status, btn_users)
                    
                    bot.send_message(
                        message.chat.id,
                        "⚡ **سلام ادمین گرامی!**\nبه پنل مدیریت تلگرامی FineVPN خوش آمدید.\nیکی از دکمه‌های زیر را انتخاب کنید:",
                        reply_markup=markup,
                        parse_mode="Markdown"
                    )
                else:
                    bot.send_message(
                        message.chat.id,
                        "👋 **سلام کاربر عزیز!**\nبرای استعلام مشخصات کانکشن خود، لطفاً **نام کاربری** یا **UUID** خود را ارسال کنید:"
                    )

            @bot.message_handler(func=lambda m: True)
            def handle_messages(message):
                text = message.text.strip()
                chat_id = str(message.chat.id)

                if chat_id == tg_admin_id:
                    if text == '📊 وضعیت پنل':
                        users = get_all_users()
                        total = len(users)
                        active = sum(1 for u in users if is_user_active(u)[0])
                        total_bytes = sum(u["used_bytes"] for u in users)
                        total_gb = round(total_bytes / (1024 ** 3), 2)

                        msg = (
                            f"🌐 **وضعیت سرور FineVPN**\n"
                            f"━━━━━━━━━━━━━━━━━━\n"
                            f"👥 کل کاربران: {total} کاربر\n"
                            f"🟢 کاربران فعال: {active} کاربر\n"
                            f"📊 مصرف کل دیتابیس: {total_gb} GB\n"
                            f"━━━━━━━━━━━━━━━━━━"
                        )
                        bot.send_message(chat_id, msg, parse_mode="Markdown")

                    elif text == '👥 لیست کاربران':
                        users = get_all_users()
                        if not users:
                            bot.send_message(chat_id, "هیچ کاربری یافت نشد.")
                            return

                        msg = "👥 **لیست کاربران پنل (نمایش ۱۵ کاربر آخر):**\n\n"
                        for u in users[:15]:
                            active, _ = is_user_active(u)
                            status = "🟢" if active else "🔴"
                            used = round(u["used_bytes"] / (1024 ** 3), 2)
                            msg += f"{status} `{u['name']}` | {used}/{u['quota_gb']} GB\n"

                        if len(users) > 15:
                            msg += f"\nو {len(users) - 15} کاربر دیگر..."

                        bot.send_message(chat_id, msg, parse_mode="Markdown")

                else:
                    conn = get_db()
                    c = conn.cursor()
                    c.execute("SELECT * FROM users WHERE name = ? OR uuid = ?", (text, text))
                    user = c.fetchone()
                    conn.close()

                    if user:
                        u = dict(user)
                        used_gb = round(u["used_bytes"] / (1024 ** 3), 2)
                        
                        active, reason = is_user_active(u)
                        if active:
                            status = "فعال 🟢"
                        else:
                            if reason == "limit_exceeded":
                                status = "اتمام حجم 🔴"
                            elif reason == "expired":
                                status = "پایان اعتبار زمانی 🔴"
                            else:
                                status = "غیرفعال 🔴"
                        
                        try:
                            created_dt = datetime.fromisoformat(u["created_at"])
                            elapsed_days = (datetime.now() - created_dt).days
                            days_left = max(0, u["expire_days"] - elapsed_days)
                        except Exception:
                            days_left = u["expire_days"]

                        msg = (
                            f"👤 **مشخصات اشتراک شما**\n"
                            f"━━━━━━━━━━━━━\n"
                            f"🆔 نام کاربری: `{u['name']}`\n"
                            f"⚡ وضعیت اکانت: {status}\n"
                            f"📊 ترافیک مصرفی: {used_gb} GB\n"
                            f"💾 سقف حجم کل: {u['quota_gb']} GB\n"
                            f"📅 اعتبار باقی‌مانده: {days_left} روز\n"
                            f"━━━━━━━━━━━━━"
                        )
                        bot.send_message(chat_id, msg, parse_mode="Markdown")
                    else:
                        bot.send_message(chat_id, "❌ کاربری با این نام یا UUID یافت نشد.")

            print("[Telegram Bot] Bot polling started successfully.")
            bot.infinity_polling(timeout=10, long_polling_timeout=5)

        except Exception as e:
            print("[Telegram Bot] Polling crash/error, restarting in 10s:", e)
            time.sleep(10)

def start_telegram_bot():
    t = threading.Thread(target=run_telegram_bot_thread, daemon=True)
    t.start()

if __name__ == "__main__":
    init_db()
    restart_xray()
    start_nginx()
    start_stats_collector()
    start_telegram_bot()
    app.run(host="0.0.0.0", port=FLASK_PORT)
