"""Telegram reminders before scheduled economic releases. Standard library only.

Dates come from the EVENTS list inside index.html, so the page and the bot never disagree.
Modes: run (default), test (send one message), setup (tell each sender their chat id).
"""
import datetime as dt
import json
import os
import re
import sys
import time
import urllib.request

UTC = dt.timezone.utc
UAE = dt.timezone(dt.timedelta(hours=4))
API = os.environ.get("TELEGRAM_API", "https://api.telegram.org")
TOKEN = os.environ.get("TELEGRAM_TOKEN", "").strip()
CHAT = os.environ.get("TELEGRAM_CHAT_ID", "").strip()
PAGE = os.environ.get("PAGE_URL", "").strip()
STATE = "state/sent.json"

# ---- settings you can change ----
STRONG = {"NFP", "CPI", "FOMC", "PCE"}   # releases that get reminders
OFFSETS = [30, 5]                        # minutes before the release
DIGEST_HOUR_UTC = 4                      # 08:00 UAE, only on days with a release
LOOKAHEAD = 180                          # minutes a run may wait, so late GitHub starts do not miss a release
# ---------------------------------

NAMES = {"NFP": "الوظائف الأمريكية (NFP)", "CPI": "التضخم الأمريكي (CPI)", "PCE": "تضخم PCE الأمريكي",
         "PPI": "أسعار المنتجين (PPI)", "RETAIL": "مبيعات التجزئة الأمريكية", "FOMC": "قرار فايدة الفيدرالي (FOMC)",
         "ECB": "قرار المركزي الأوروبي (ECB)", "BOE": "قرار بنك إنجلترا (BOE)", "BOJ": "قرار بنك اليابان (BOJ) تقريبًا"}


def load_events(path="index.html"):
    text = open(path, encoding="utf-8").read()
    rows = json.loads(re.search(r"const EVENTS = (\[\[.*?\]\]);", text)[1])
    return sorted((dt.datetime.strptime(t, "%Y-%m-%dT%H:%MZ").replace(tzinfo=UTC), k) for t, k in rows)


def call(method, **data):
    if not TOKEN:
        sys.exit("TELEGRAM_TOKEN secret is missing")
    req = urllib.request.Request(f"{API}/bot{TOKEN}/{method}", json.dumps(data).encode(),
                                 {"Content-Type": "application/json"})
    for attempt in range(3):
        try:
            with urllib.request.urlopen(req, timeout=20) as r:
                return json.load(r)["result"]
        except Exception as e:                      # never print the request: it holds the token
            error = f"{type(e).__name__} {getattr(e, 'code', '')}"
            time.sleep(3 * (attempt + 1))
    sys.exit(f"Telegram {method} failed: {error}")


def send(text, chat=None):
    if not (chat or CHAT):
        sys.exit("TELEGRAM_CHAT_ID secret is missing")
    call("sendMessage", chat_id=chat or CHAT, text=text, disable_web_page_preview=True)


def clock(t):
    h = t.astimezone(UAE)
    return f"{h.hour % 12 or 12}:{h.minute:02d} {'مساءً' if h.hour >= 12 else 'صباحًا'}"


def names(kinds):
    return "\n".join(f"◆ {NAMES.get(k, k)}" for k in kinds)


def reminder(when, kinds, now):
    left = max(1, round((when - now).total_seconds() / 60))
    text = (f"⏰ فاضل {left} {'دقايق' if 3 <= left <= 10 else 'دقيقة'}\n{names(kinds)}\nالساعة {clock(when)} بتوقيت الإمارات\n\n"
            "⚠ السبريد بيوسع والحركة بتبقى عنيفة. راجع صفقاتك المفتوحة، وبلاش دخول جديد دلوقتي.")
    return text + (f"\n\nالصفحة: {PAGE}" if PAGE else "")


def digest(groups, remaining):
    lines = "\n".join(f"{clock(w)}: {' + '.join(NAMES.get(k, k) for k in ks)}" for w, ks in groups)
    if remaining <= 10:
        lines += f"\n\n◆ فاضل {remaining} مواعيد بس في الصفحة. محتاجة تتحدّث بالسنة الجديدة."
    return f"📅 أخبار النهارده بتوقيت الإمارات\n{lines}" + (f"\n\nالصفحة: {PAGE}" if PAGE else "")


def group(events):
    out = {}
    for when, kind in events:
        out.setdefault(when, []).append(kind)
    return sorted(out.items())


def load_state():
    try:
        return set(json.load(open(STATE)))
    except (OSError, ValueError):
        return set()


def save_state(sent, now):
    keep = sorted(s for s in sent if s[:10] >= (now - dt.timedelta(days=3)).strftime("%Y-%m-%d"))
    os.makedirs("state", exist_ok=True)
    json.dump(keep, open(STATE, "w"))


def run(now_fn=lambda: dt.datetime.now(UTC), sleep=time.sleep):
    events = load_events()
    strong = group([e for e in events if e[1] in STRONG])
    sent, start = load_state(), now_fn()

    today = [g for g in group(events) if g[0].date() == start.date() and g[0] > start]
    key = f"{start:%Y-%m-%d}|digest"
    if today and DIGEST_HOUR_UTC <= start.hour < 12 and key not in sent:
        send(digest(today, sum(e[0] > start for e in events)))
        sent.add(key)
        save_state(sent, start)

    jobs = []
    for when, kinds in strong:
        for off in OFFSETS:
            at = when - dt.timedelta(minutes=off)
            if when > start and at <= start + dt.timedelta(minutes=LOOKAHEAD):
                jobs.append((at, when, kinds, off))
    for at, when, kinds, off in sorted(jobs):
        key = f"{when:%Y-%m-%dT%H:%M}|{off}"
        if key in sent:
            continue
        wait = (at - now_fn()).total_seconds()
        if wait > 0:
            sleep(wait)
        now = now_fn()
        # A late run sends only the reminder closest to the release, not both together
        newer = any(o < off and when - dt.timedelta(minutes=o) <= now for o in OFFSETS)
        if now < when and not newer:
            send(reminder(when, kinds, now))
        sent.add(key)
        save_state(sent, now)

    print(f"checked {start:%Y-%m-%d %H:%M} UTC, reminders handled: {len(jobs)}")


def setup():
    chats = {u["message"]["chat"]["id"] for u in call("getUpdates") if u.get("message", {}).get("chat", {}).get("type") == "private"}
    for c in chats:
        send(f"✔ البوت شايفك.\nرقم الشات بتاعك:\n{c}\n\nحطه في GitHub Secret اسمه TELEGRAM_CHAT_ID", c)
    print(f"answered {len(chats)} chat(s)")          # the ids themselves stay out of the public log
    if not chats:
        sys.exit("No messages found: open the bot in Telegram, press Start, then run setup again")


if __name__ == "__main__":
    mode = sys.argv[1] if len(sys.argv) > 1 else "run"
    if mode == "setup":
        setup()
    elif mode == "test":
        nxt = next((g for g in group(load_events()) if g[0] > dt.datetime.now(UTC) and set(g[1]) & STRONG), None)
        send("✔ البوت شغال." + (f"\nأول خبر قوي جاي:\n{names(nxt[1])}\n{nxt[0].astimezone(UAE):%d/%m/%Y} الساعة {clock(nxt[0])}" if nxt else ""))
    else:
        run()
