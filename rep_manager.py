import os
import sys
import time
import signal
import logging
import sqlite3
import subprocess

from pathlib import Path
from urllib.parse import urlsplit, urlunsplit, parse_qsl, urlencode

from dotenv import load_dotenv
from cryptography.fernet import Fernet, InvalidToken


BASE_DIR = Path(__file__).resolve().parent
load_dotenv(BASE_DIR / ".env")

AGENCY_DB = Path(
    os.getenv("AGENCY_DB", str(BASE_DIR / "niro_agencies.sqlite3"))
)

DATA_DIR = Path(
    os.getenv("NIRO_DATA_DIR", str(BASE_DIR / "data"))
)

REP_DATA_DIR = DATA_DIR / "representatives"

ENCRYPTION_KEY = os.getenv("NIRO_TOKEN_ENCRYPTION_KEY", "").strip()
MAIN_WEBAPP_URL = os.getenv("NIRO_WEBAPP_URL", "").strip()

POLL_SECONDS = max(5, int(os.getenv("NIRO_REP_POLL_SECONDS", "10")))

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [REP-MANAGER] %(levelname)s: %(message)s"
)

log = logging.getLogger("rep_manager")

processes = {}
stopping = False


def get_cipher():
    if not ENCRYPTION_KEY:
        raise RuntimeError("NIRO_TOKEN_ENCRYPTION_KEY is not configured")
    return Fernet(ENCRYPTION_KEY.encode())


def database():
    con = sqlite3.connect(str(AGENCY_DB), timeout=30)
    con.row_factory = sqlite3.Row
    return con


def load_active_representatives():
    if not AGENCY_DB.exists():
        return []

    with database() as con:
        return con.execute("""
            SELECT bot_id, owner_id, token_encrypted
            FROM representatives
            WHERE status='active'
            ORDER BY created_at ASC
        """).fetchall()


def make_webapp_url(bot_id):
    if not MAIN_WEBAPP_URL:
        raise RuntimeError("NIRO_WEBAPP_URL is not configured")

    parts = urlsplit(MAIN_WEBAPP_URL)
    query = dict(parse_qsl(parts.query, keep_blank_values=True))
    query["tenant_id"] = str(bot_id)

    return urlunsplit((
        parts.scheme,
        parts.netloc,
        parts.path,
        urlencode(query),
        parts.fragment
    ))


def start_representative(row):
    bot_id = int(row["bot_id"])
    owner_id = int(row["owner_id"])

    if bot_id in processes and processes[bot_id].poll() is None:
        return

    if bot_id in processes:
        processes.pop(bot_id, None)

    token = get_cipher().decrypt(
        row["token_encrypted"].encode()
    ).decode()

    REP_DATA_DIR.mkdir(parents=True, exist_ok=True)

    tenant_db = (REP_DATA_DIR / f"{bot_id}.sqlite3").resolve()

    env = os.environ.copy()
    env["BOT_TOKEN"] = token
    env["OWNER_ID"] = str(owner_id)
    env["ADMIN_IDS"] = str(owner_id)
    env["DB_PATH"] = str(tenant_db)
    env["NIRO_WEBAPP_URL"] = make_webapp_url(bot_id)
    env["NIRO_TENANT_ID"] = str(bot_id)
    env["NIRO_DISABLE_AGENCY"] = "1"
    env["PYTHONUNBUFFERED"] = "1"

    # The child receives its token through its environment, never its arguments.
    proc = subprocess.Popen(
        [sys.executable, "-u", str(BASE_DIR / "bot.py")],
        cwd=str(BASE_DIR),
        env=env
    )

    processes[bot_id] = proc
    log.info("Started representative bot id=%s pid=%s", bot_id, proc.pid)


def stop_representative(bot_id):
    proc = processes.pop(bot_id, None)

    if proc is None or proc.poll() is not None:
        return

    log.info("Stopping representative bot id=%s", bot_id)
    proc.terminate()

    try:
        proc.wait(timeout=15)
    except subprocess.TimeoutExpired:
        proc.kill()
        proc.wait(timeout=5)


def reconcile():
    rows = load_active_representatives()
    active_ids = {int(row["bot_id"]) for row in rows}

    for bot_id in list(processes):
        proc = processes[bot_id]

        if bot_id not in active_ids:
            stop_representative(bot_id)
        elif proc.poll() is not None:
            log.warning(
                "Representative bot exited id=%s code=%s",
                bot_id,
                proc.returncode
            )
            processes.pop(bot_id, None)

    for row in rows:
        bot_id = int(row["bot_id"])
        proc = processes.get(bot_id)

        if proc is None or proc.poll() is not None:
            try:
                start_representative(row)
            except InvalidToken:
                log.exception(
                    "Cannot decrypt token for representative id=%s",
                    bot_id
                )
            except Exception:
                log.exception(
                    "Could not start representative id=%s",
                    bot_id
                )


def shutdown(signum=None, frame=None):
    global stopping
    stopping = True
    log.info("Shutdown requested")

    for bot_id in list(processes):
        stop_representative(bot_id)


def main():
    signal.signal(signal.SIGTERM, shutdown)
    signal.signal(signal.SIGINT, shutdown)

    log.info("Representative manager started")
    log.info("Agency database: %s", AGENCY_DB)
    log.info("Representative data directory: %s", REP_DATA_DIR)

    while not stopping:
        try:
            reconcile()
        except Exception:
            log.exception("Reconciliation failed")

        for _ in range(POLL_SECONDS):
            if stopping:
                break
            time.sleep(1)

    shutdown()
    log.info("Representative manager stopped")


if __name__ == "__main__":
    main()
