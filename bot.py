#!/usr/bin/env python3
"""Telegram bot wrapper for the ZX / OB56 account generator (zx_gen.py).

Commands:
    /start, /help                 - usage
    /regions                      - list available regions
    /gen [region] [count] [prefix] - generate accounts (e.g. /gen BD 5 ZX)
    /status                       - current job progress
    /cancel                       - stop the running job
    /accounts [n]                 - list saved accounts (default last 10)
    /export                       - send accounts.txt / accounts.json
    /id                           - show chat / user id

Environment:
    BOT_TOKEN          - Telegram bot token (required)
    ALLOWED_USER_IDS   - optional comma-separated Telegram user ids allowed to use it
"""

import asyncio
import os
import time
from pathlib import Path

import aiohttp

import zx_gen

BASE_DIR = Path(__file__).resolve().parent
TOKEN = os.environ.get("BOT_TOKEN", "9010531482:AAGFComkuO6cSDDWszyy_f7Q8QkU4NVnDn0").strip()
ALLOWED_USER_IDS = {
    x.strip() for x in os.environ.get("ALLOWED_USER_IDS", "").split(",") if x.strip()
}

API_ROOT = f"https://api.telegram.org/bot{TOKEN}"
ACCOUNTS_TXT = BASE_DIR / "accounts.txt"
ACCOUNTS_JSON = BASE_DIR / "accounts.json"

REGION_NAMES = dict(zx_gen.REGION_LABELS)
REGIONS = [code for code, _ in zx_gen.REGION_LABELS]
for _code in zx_gen.REGION_LANG:
    if _code not in REGION_NAMES:
        REGIONS.append(_code)
        REGION_NAMES[_code] = _code

MAX_COUNT = 50
DEFAULT_COUNT = 4
DEFAULT_REGION = "BD"
DEFAULT_PREFIX = "ZX"

HELP_TEXT = (
    "ZX GEN bot - Free Fire (OB56) account generator\n\n"
    "/gen [region] [count] [prefix]  - generate accounts\n"
    "    e.g. /gen BD 5 ZX   (region defaults to BD, count to 4)\n"
    "/regions  - list regions\n"
    "/status   - progress of the running job\n"
    "/cancel   - stop the running job\n"
    "/accounts [n]  - show saved accounts\n"
    "/export   - send accounts.txt / accounts.json\n"
    "/id       - your chat / user id"
)


# --------------------------------------------------------------------------- #
# Telegram API helpers
# --------------------------------------------------------------------------- #
async def api(session: aiohttp.ClientSession, method: str, **params):
    url = f"{API_ROOT}/{method}"
    for attempt in range(3):
        try:
            async with session.post(
                url, json=params, timeout=aiohttp.ClientTimeout(total=70)
            ) as resp:
                data = await resp.json(content_type=None)
            if data.get("ok"):
                return data.get("result")
            if data.get("error_code") == 429:
                ra = int((data.get("parameters") or {}).get("retry_after", 3))
                await asyncio.sleep(ra + 1)
                continue
            print(f"[api] {method} failed: {data.get('description')}", flush=True)
            return None
        except Exception as exc:  # network hiccup -> retry
            print(f"[api] {method} error: {type(exc).__name__}: {exc}", flush=True)
            await asyncio.sleep(1.5 * (attempt + 1))
    return None


async def send_message(session, chat_id, text, **extra):
    return await api(
        session,
        "sendMessage",
        chat_id=chat_id,
        text=str(text)[:4096],
        disable_web_page_preview=True,
        **extra,
    )


async def edit_message(session, chat_id, message_id, text):
    return await api(
        session,
        "editMessageText",
        chat_id=chat_id,
        message_id=message_id,
        text=str(text)[:4096],
        disable_web_page_preview=True,
    )


async def send_document(session, chat_id, path: Path, caption: str = ""):
    if not path.exists() or path.stat().st_size == 0:
        return None
    form = aiohttp.FormData()
    form.add_field("chat_id", str(chat_id))
    if caption:
        form.add_field("caption", caption[:1024])
    form.add_field("document", path.read_bytes(), filename=path.name)
    try:
        async with session.post(
            f"{API_ROOT}/sendDocument", data=form, timeout=aiohttp.ClientTimeout(total=180)
        ) as resp:
            data = await resp.json(content_type=None)
        return data.get("result") if data.get("ok") else None
    except Exception as exc:
        print(f"[api] sendDocument error: {type(exc).__name__}: {exc}", flush=True)
        return None


# --------------------------------------------------------------------------- #
# Job state + progress hooks into zx_gen
# --------------------------------------------------------------------------- #
class Job:
    def __init__(self, chat_id, region, count, prefix, message_id):
        self.chat_id = chat_id
        self.region = region
        self.count = count
        self.prefix = prefix
        self.message_id = message_id
        self.done = 0
        self.total = count
        self.status = "starting..."
        self.uids = []
        self.last_error = ""
        self.started = time.time()
        self.task = None
        self.finished = False
        self.cancelled = False


class State:
    job = None
    dirty = False
    chat_lock = None


STATE = State()


def _progress_text(job: Job) -> str:
    bar_len = 16
    total = job.total or job.count or 1
    filled = int(bar_len * job.done / total)
    bar = "█" * filled + "░" * (bar_len - filled)
    pct = int(100 * job.done / total)
    lines = [
        f"ZX GEN · {job.region} · {job.count} account(s)",
        f"[{bar}] {pct}% ({job.done}/{total})",
        f"Status: {job.status}",
    ]
    if job.uids:
        lines.append("Latest ID: " + ", ".join(job.uids[-3:]))
    if job.last_error:
        lines.append("Last error: " + job.last_error)
    lines.append(f"Elapsed: {int(time.time() - job.started)}s")
    return "\n".join(lines)


def _hook_progress(region, done, total, status, uid_list):
    job = STATE.job
    if job is None:
        return
    job.region = str(region or job.region)
    job.done = int(done or 0)
    job.total = int(total or job.count or 1)
    job.status = str(status or "")[:120]
    job.uids = [str(u) for u in (uid_list or [])][-3:]
    STATE.dirty = True


def _hook_log(msg, color=None):
    job = STATE.job
    if job is not None:
        job.last_error = str(msg)[:150]
        STATE.dirty = True


# Route zx_gen's own progress/log output into the Telegram job.
zx_gen._render_progress = _hook_progress
zx_gen._log = _hook_log


# --------------------------------------------------------------------------- #
# Commands
# --------------------------------------------------------------------------- #
def _fmt_summary(job: Job, accounts, elapsed: float, cancelled: bool = False) -> str:
    head = "Cancelled" if cancelled else "Done"
    lines = [
        f"{head}: {len(accounts)}/{job.count} account(s) · {job.region} · prefix {job.prefix}",
        f"Time: {elapsed:.0f}s",
        f"Region verified {job.region}: {sum(1 for a in accounts if a.get('region_ok', True))}/{len(accounts)}",
    ]
    for i, acc in enumerate(accounts[:10], 1):
        uid = acc.get("uid", "?")
        pwd = acc.get("password", "?")
        lvl = acc.get("level", "?")
        lines.append(f"{i}. {uid}:{pwd}  Lv{lvl}")
    if len(accounts) > 10:
        lines.append(f"... and {len(accounts) - 10} more (see /export)")
    if job.last_error:
        lines.append(f"Last error: {job.last_error}")
    return "\n".join(lines)


async def _run_job(session, job: Job):
    try:
        accounts = await zx_gen.auto_generate_accounts(
            count=job.count, region=job.region, name_prefix=job.prefix
        )
    except asyncio.CancelledError:
        job.cancelled = True
        job.finished = True
        job.status = "cancelled"
        accounts = []
        text = (
            f"Cancelled: {job.done}/{job.count} created so far.\n"
            f"Time: {time.time() - job.started:.0f}s"
        )
        await edit_message(session, job.chat_id, job.message_id, text)
        raise
    except Exception as exc:
        job.finished = True
        job.status = "error"
        await edit_message(
            session,
            job.chat_id,
            job.message_id,
            f"Job failed: {type(exc).__name__}: {str(exc)[:200]}",
        )
        return

    job.finished = True
    job.done = max(job.done, len(accounts))
    elapsed = time.time() - job.started
    await edit_message(session, job.chat_id, job.message_id, _fmt_summary(job, accounts, elapsed))
    if accounts:
        for path, cap in ((ACCOUNTS_TXT, "accounts.txt"), (ACCOUNTS_JSON, "accounts.json")):
            if path.exists() and path.stat().st_size > 0:
                await send_document(session, job.chat_id, path, cap)


def _parse_gen_args(args):
    region = None
    count = None
    prefix = None
    for raw in args:
        tok = raw.strip()
        if not tok:
            continue
        up = tok.upper()
        if up in REGIONS and region is None:
            region = up
        elif tok.isdigit() and count is None:
            count = int(tok)
        elif region is None and tok.lower() == "bd":
            region = "BD"
        elif prefix is None:
            prefix = "".join(ch for ch in up if ch.isalnum())[:6] or None
    region = region or DEFAULT_REGION
    count = count or DEFAULT_COUNT
    count = max(1, min(MAX_COUNT, count))
    prefix = prefix or DEFAULT_PREFIX
    return region, count, prefix


async def cmd_gen(session, chat_id, args):
    if STATE.job is not None and not STATE.job.finished:
        await send_message(session, chat_id, "A job is already running. Use /status or /cancel.")
        return

    region, count, prefix = _parse_gen_args(args)
    msg = await send_message(
        session, chat_id, f"Starting: {count}x {region} · prefix {prefix} ..."
    )
    message_id = (msg or {}).get("message_id")
    job = Job(chat_id, region, count, prefix, message_id)
    STATE.job = job
    STATE.dirty = True
    job.task = asyncio.create_task(_run_job(session, job))


async def cmd_status(session, chat_id):
    job = STATE.job
    if job is None:
        await send_message(session, chat_id, "No job running.")
    elif job.finished and not job.cancelled:
        await send_message(session, chat_id, "Last job finished. Send /gen to start a new one.")
    else:
        await send_message(session, chat_id, _progress_text(job))


async def cmd_cancel(session, chat_id):
    job = STATE.job
    if job is None or job.finished:
        await send_message(session, chat_id, "Nothing to cancel.")
        return
    job.task.cancel()
    await send_message(session, chat_id, f"Cancelling... ({job.done}/{job.count} done)")


async def cmd_accounts(session, chat_id, args):
    n = 10
    if args and args[0].isdigit():
        n = max(1, min(50, int(args[0])))
    try:
        accounts = zx_gen.load_accounts()
    except Exception:
        accounts = []
    if not accounts:
        await send_message(session, chat_id, "No accounts saved yet. Use /gen to create some.")
        return
    lines = [f"Saved accounts: {len(accounts)}", ""]
    for acc in accounts[-n:]:
        lines.append(f"{acc.get('uid')}:{acc.get('password')}")
    await send_message(session, chat_id, "\n".join(lines))


async def cmd_export(session, chat_id):
    sent = False
    for path, cap in ((ACCOUNTS_TXT, "accounts.txt"), (ACCOUNTS_JSON, "accounts.json")):
        if path.exists() and path.stat().st_size > 0:
            await send_document(session, chat_id, path, cap)
            sent = True
    if not sent:
        await send_message(session, chat_id, "No account files yet. Use /gen first.")


async def cmd_regions(session, chat_id):
    lines = ["Regions:"]
    for code in REGIONS:
        lines.append(f"{code} - {REGION_NAMES.get(code, code)}")
    await send_message(session, chat_id, "\n".join(lines))


COMMANDS = {
    "start": None,
    "help": None,
    "gen": cmd_gen,
    "status": cmd_status,
    "cancel": cmd_cancel,
    "accounts": cmd_accounts,
    "export": cmd_export,
    "regions": cmd_regions,
}


async def handle_update(session, update):
    msg = update.get("message") or update.get("edited_message")
    if not msg:
        return
    chat = msg.get("chat") or {}
    chat_id = chat.get("id")
    from_user = msg.get("from") or {}
    text = (msg.get("text") or "").strip()
    if not chat_id or not text:
        return

    if ALLOWED_USER_IDS:
        uid_s = str(from_user.get("id", ""))
        chat_s = str(chat_id)
        if uid_s not in ALLOWED_USER_IDS and chat_s not in ALLOWED_USER_IDS:
            await send_message(session, chat_id, "Not authorized. Ask the bot owner to add your id.")
            return

    parts = text.split()
    cmd = parts[0].lower().lstrip("/").split("@")[0]
    args = parts[1:]

    if cmd == "id":
        await send_message(
            session, chat_id, f"chat_id: {chat_id}\nuser_id: {from_user.get('id')}"
        )
        return

    if cmd in ("start", "help"):
        await send_message(session, chat_id, HELP_TEXT)
        return

    if cmd not in COMMANDS:
        await send_message(
            session, chat_id, "Unknown command. Send /help to see what I can do."
        )
        return

    try:
        await COMMANDS[cmd](session, chat_id, args)
    except Exception as exc:
        print(f"[cmd] {cmd} error: {type(exc).__name__}: {exc}", flush=True)
        await send_message(session, chat_id, f"Command failed: {type(exc).__name__}")


# --------------------------------------------------------------------------- #
# Loops
# --------------------------------------------------------------------------- #
async def ticker_loop(session):
    while True:
        await asyncio.sleep(3)
        job = STATE.job
        if job is not None and STATE.dirty and job.message_id:
            STATE.dirty = False
            await edit_message(session, job.chat_id, job.message_id, _progress_text(job))


async def poll_loop(session):
    offset = None
    while True:
        try:
            params = {"timeout": 30, "allowed_updates": ["message"]}
            if offset is not None:
                params["offset"] = offset
            async with session.post(
                f"{API_ROOT}/getUpdates",
                json=params,
                timeout=aiohttp.ClientTimeout(total=60),
            ) as resp:
                data = await resp.json(content_type=None)
            if data.get("ok"):
                for upd in data.get("result", []):
                    offset = upd["update_id"] + 1
                    asyncio.create_task(handle_update(session, upd))
            else:
                await asyncio.sleep(3)
        except asyncio.CancelledError:
            raise
        except Exception as exc:
            print(f"[poll] {type(exc).__name__}: {exc}", flush=True)
            await asyncio.sleep(3)


async def main():
    if not TOKEN:
        print("BOT_TOKEN is not set.", flush=True)
        raise SystemExit(1)

    connector = aiohttp.TCPConnector()
    async with aiohttp.ClientSession(connector=connector) as session:
        me = await api(session, "getMe")
        if not me:
            print("Telegram getMe failed - check BOT_TOKEN.", flush=True)
            raise SystemExit(1)
        print(f"[bot] running as @{me.get('username')}", flush=True)

        await api(
            session,
            "setMyCommands",
            commands=[
                {"command": "gen", "description": "generate accounts: /gen BD 4 ZX"},
                {"command": "status", "description": "show progress"},
                {"command": "cancel", "description": "stop the running job"},
                {"command": "accounts", "description": "list saved accounts"},
                {"command": "export", "description": "send account files"},
                {"command": "regions", "description": "list regions"},
                {"command": "help", "description": "usage"},
            ],
        )

        await asyncio.gather(poll_loop(session), ticker_loop(session))


if __name__ == "__main__":
    try:
        asyncio.run(main())
    except KeyboardInterrupt:
        print("\n[bot] stopped.", flush=True)
