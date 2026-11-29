"""Local Telegram bridge for Yorùbá Quick Reply.

Long-polls your bot, keeps the latest text message from one chat, and sends
the reply you approve on the glasses back to that chat. Standard library only.

    TELEGRAM_BOT_TOKEN=123:abc python telegram_bridge.py

Optional: TELEGRAM_CHAT_ID=<id> to fix the chat. Without it, the bridge locks
to the first private chat that messages the bot and prints its id.
"""
import hashlib
import json
import sqlite3
from pathlib import Path
import os
import sys
import threading
import time
import unicodedata
import urllib.error
import urllib.request
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

PORT = 8766
API = os.environ.get("TELEGRAM_API_BASE", "https://api.telegram.org")
MAX_REPLY = 1000
LOCAL_HOSTS = ("127.0.0.1", "localhost")


class TelegramError(Exception):
    pass


class TelegramRejected(TelegramError):
    pass


def call(token, method, payload, timeout=30):
    request = urllib.request.Request(
        f"{API}/bot{token}/{method}",
        data=json.dumps(payload).encode(),
        headers={"Content-Type": "application/json"},
    )
    try:
        with urllib.request.urlopen(request, timeout=timeout) as response:
            data = json.load(response)
    except urllib.error.HTTPError as error:
        try:
            data = json.load(error)
        except Exception:
            raise TelegramError(f"HTTP {error.code} with no Telegram response") from None
        if error.code >= 500:
            raise TelegramError("Telegram service unavailable")
    except urllib.error.URLError as error:
        raise TelegramError(f"Cannot reach Telegram ({error.reason})") from None
    if not data.get("ok"):
        raise TelegramRejected(data.get("description") or "Telegram request failed")
    return data["result"]


class State:
    def __init__(self, chat_id=None, ledger=":memory:"):
        self.lock = threading.Lock()
        self.send_lock = threading.Lock()
        self.chat_id = chat_id
        self.latest = None
        self.db = sqlite3.connect(ledger, check_same_thread=False)
        self.db.execute("""CREATE TABLE IF NOT EXISTS replies
            (chat INTEGER, source INTEGER, draft_hash TEXT, sent_id INTEGER,
             PRIMARY KEY(chat, source))""")

    def accept(self, update):
        """Keep a text message from the allowed chat. True if it became the latest."""
        message = update.get("message") or {}
        chat = message.get("chat") or {}
        text = message.get("text")
        if chat.get("id") is None or not isinstance(text, str):
            return False
        with self.lock:
            if self.chat_id is None:
                if chat.get("type") != "private":
                    return False
                self.chat_id = chat["id"]
                print(f"Locked to chat {self.chat_id}. "
                      f"Set TELEGRAM_CHAT_ID={self.chat_id} to keep it.", flush=True)
            if chat["id"] != self.chat_id:
                return False
            text = unicodedata.normalize("NFC", text.strip())
            if not text or text.startswith("/"):
                return False
            sender = message.get("from") or {}
            name = sender.get("first_name") or sender.get("username") or chat.get("title") or "Telegram"
            self.latest = {"id": message["message_id"], "text": text, "from": name}
            return True

    def snapshot(self):
        with self.lock:
            return {"chat_ready": self.chat_id is not None, "message": self.latest}


def send(token, state, text, reply_to):
    """Reserve before sending. Uncertain deliveries require inspection in Telegram."""
    if type(reply_to) is not int or reply_to <= 0:
        raise ValueError("An incoming message is required.")
    digest = hashlib.sha256(text.encode()).hexdigest()
    with state.send_lock:
        with state.lock:
            chat_id = state.chat_id
            if chat_id is None:
                raise ValueError("No Telegram chat yet. Send the bot a message first.")
        key = (chat_id, reply_to)
        with state.db:
            inserted = state.db.execute(
                "INSERT OR IGNORE INTO replies VALUES (?, ?, ?, NULL)", (*key, digest)
            ).rowcount
        if not inserted:
            saved, sent = state.db.execute(
                "SELECT draft_hash, sent_id FROM replies WHERE chat=? AND source=?", key
            ).fetchone()
            if sent is None:
                raise ValueError("Delivery unconfirmed. Check Telegram. Start a new incoming message to try again.")
            if saved != digest:
                raise ValueError("A different draft was already sent for this message. Check Telegram.")
            return {"ok": True, "message_id": sent, "duplicate": True}
        payload = {"chat_id": chat_id, "text": text, "reply_parameters": {"message_id": reply_to}}
        try:
            sent = call(token, "sendMessage", payload)["message_id"]
        except TelegramRejected:
            with state.db:
                state.db.execute("DELETE FROM replies WHERE chat=? AND source=?", key)
            raise
        except Exception:
            raise TelegramError("Delivery unconfirmed. Check Telegram before starting another reply.") from None
        with state.db:
            state.db.execute("UPDATE replies SET sent_id=? WHERE chat=? AND source=?", (sent, *key))
        return {"ok": True, "message_id": sent}


def poll(token, state):
    offset = None
    while True:
        try:
            payload = {"timeout": 25, "allowed_updates": ["message"]}
            if offset is not None:
                payload["offset"] = offset
            for update in call(token, "getUpdates", payload, timeout=40):
                offset = update["update_id"] + 1
                if state.accept(update):
                    print("New message received.", flush=True)
        except Exception as error:
            print(f"Telegram polling error: {error}", flush=True)
            time.sleep(3)


def make_handler(token, state):
    class Handler(BaseHTTPRequestHandler):
        def log_message(self, *args):
            pass

        def reply(self, code, data):
            body = json.dumps(data, ensure_ascii=False).encode()
            self.send_response(code)
            self.send_header("Content-Type", "application/json; charset=utf-8")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

        def local(self):
            host = (self.headers.get("Host") or "").rsplit(":", 1)[0]
            return host in LOCAL_HOSTS

        def do_GET(self):
            if not self.local():
                return self.send_error(403)
            if self.path != "/api/telegram/latest":
                return self.send_error(404)
            self.reply(200, state.snapshot())

        def do_POST(self):
            # JSON-only so a cross-site page cannot post without a CORS preflight,
            # which this service never grants.
            if not self.local() or not (self.headers.get("Content-Type") or "").startswith("application/json"):
                return self.send_error(403)
            if self.path != "/api/telegram/send":
                return self.send_error(404)
            try:
                size = int(self.headers.get("Content-Length", 0))
                if not 0 < size <= 8192:
                    raise ValueError
                data = json.loads(self.rfile.read(size))
                text = unicodedata.normalize("NFC", str(data.get("text", "")).strip())
                reply_to = data.get("reply_to")
                if not text or len(text) > MAX_REPLY or not (reply_to is None or type(reply_to) is int):
                    raise ValueError
            except ValueError:
                return self.reply(400, {"ok": False, "error": "Expected a short reply."})
            try:
                self.reply(200, send(token, state, text, reply_to))
            except ValueError as error:
                self.reply(409, {"ok": False, "error": str(error)})
            except TelegramError as error:
                self.reply(502, {"ok": False, "error": str(error)})

    return Handler


def main():
    token = os.environ.get("TELEGRAM_BOT_TOKEN", "").strip()
    if not token:
        sys.exit("Set TELEGRAM_BOT_TOKEN (from @BotFather) first.")
    chat = os.environ.get("TELEGRAM_CHAT_ID", "").strip()
    store = Path.home() / ".yoruba-quick-reply"
    store.mkdir(mode=0o700, exist_ok=True)
    bot_id = hashlib.sha256(token.split(":")[0].encode()).hexdigest()[:24]
    state = State(int(chat) if chat else None, store / f"{bot_id}.sqlite3")
    try:
        me = call(token, "getMe", {})
        # Start from new messages only and clear any webhook that would block polling.
        call(token, "deleteWebhook", {"drop_pending_updates": True})
    except TelegramError as error:
        sys.exit(f"Telegram rejected the bot token or is unreachable: {error}")
    threading.Thread(target=poll, args=(token, state), daemon=True).start()
    print(f"Telegram bridge ready on 127.0.0.1:{PORT} as @{me.get('username')}", flush=True)
    if state.chat_id is None:
        print("Waiting for the first private message to the bot…", flush=True)
    ThreadingHTTPServer(("127.0.0.1", PORT), make_handler(token, state)).serve_forever()


if __name__ == "__main__":
    main()
