import os, time, json, threading, random, datetime, html
from pathlib import Path
from flask import Flask, Response, jsonify, send_file

# -------------------------------
# Config
# -------------------------------
PORT = int(os.environ.get("PORT", 8080))
BASE_DIR = Path(__file__).resolve().parent
DATA_DIR = Path(os.environ.get("DATA_DIR", "data"))
DATA_DIR.mkdir(parents=True, exist_ok=True)

HARVEST_LOG = DATA_DIR / "harvest_log.jsonl"
OPTIMIZED_FEED = DATA_DIR / "optimized_feed.json"

HARVEST_INTERVAL_SEC = 60         # pull once per minute
OPTIMIZE_INTERVAL_SEC = 120       # rebuild feed every 2 minutes
MAX_ITEMS_IN_FEED = 50

# Public free endpoints (no API keys required)
# NOTE: api.publicapis.org was removed — that service shut down.
ENDPOINTS = [
    "https://catfact.ninja/fact",
    "https://dog.ceo/api/breeds/image/random",
    "https://api.adviceslip.com/advice",
    "https://api.chucknorris.io/jokes/random"
]

# -------------------------------
# Business demo config
# -------------------------------
# One place to rebrand the whole site for a client: set these as
# environment variables on the host, or edit the defaults below.
BIZ_NAME    = os.environ.get("BIZ_NAME", "Riverbend Auto & Diesel")
BIZ_TAGLINE = os.environ.get("BIZ_TAGLINE", "Diesel & auto repair that treats you straight")
BIZ_PHONE   = os.environ.get("BIZ_PHONE", "(928) 555-0147")
BIZ_AREA    = os.environ.get("BIZ_AREA", "Laughlin · Bullhead City · Cal-Nev-Ari")

# Rotating shop updates generated locally (no network needed), so the
# feed always has fresh, business-relevant content — even offline.
SHOP_UPDATES = [
    ("Tip", "Desert heat kills batteries early. If yours is over 3 years old, swing by for a free load test before it strands you."),
    ("Special", "This month: $20 off a full diesel diagnostic. Mention this page when you book."),
    ("Tip", "Fuel filters are cheap insurance on a diesel. Clogged filter = low power and hard starts. Every 15k miles is a good rhythm out here."),
    ("Shop news", "Now offering fleet service for local businesses — one call, we keep your trucks rolling."),
    ("Tip", "A/C blowing warm at idle but cold on the highway? Classic fan-clutch or condenser-airflow symptom. Don't just add refrigerant."),
    ("Reminder", "Check your coolant level on a cold engine. Low coolant in desert heat turns a small leak into a big repair fast."),
    ("Tip", "DEF has a shelf life, and desert heat shortens it. Buy from high-turnover stores and don't top off with old jugs from the shed."),
    ("Shop news", "Same-week appointments open for diagnostics. Call in the morning for the fastest slot."),
    ("Tip", "Belts and hoses fail from the inside out in this heat. If they're over 5 years old, they're on borrowed time."),
    ("Special", "Free battery and charging-system test with any service this month."),
    ("Tip", "Hard start on a cold morning with white smoke? Could be glow plugs — or one weak battery dragging the pair down."),
    ("Reminder", "Tire pressure climbs with desert heat. Check it cold, in the morning, not after a highway run."),
    ("Shop news", "We work on Cummins, Power Stroke, and Duramax — plus gas trucks and family cars."),
    ("Tip", "Transmission fluid that smells burnt is telling you something. Catching it early is the difference between a service and a rebuild."),
]
_shop_idx = 0

def shop_update_record():
    global _shop_idx
    kind, text = SHOP_UPDATES[_shop_idx % len(SHOP_UPDATES)]
    _shop_idx += 1
    return {
        "ts": utcnow().isoformat().replace("+00:00", "Z"),
        "source": "shop-updates",
        "data": {"kind": kind, "update": text}
    }

def utcnow():
    return datetime.datetime.now(datetime.timezone.utc)

# -------------------------------
# Harvest (Module 1)
# -------------------------------
import requests

_tick = 0

def harvest_once():
    global _tick
    _tick += 1
    # Every other harvest is a shop update, so business content stays
    # front and center in the feed; the rest is light filler content.
    if _tick % 2 == 0:
        record = shop_update_record()
    else:
        url = random.choice(ENDPOINTS)
        try:
            r = requests.get(url, timeout=12)
            payload = r.json() if r.ok else {"status": r.status_code, "text": r.text[:500]}
        except Exception as e:
            payload = {"error": str(e)}
        record = {
            "ts": utcnow().isoformat().replace("+00:00", "Z"),
            "source": url,
            "data": payload
        }
    with HARVEST_LOG.open("a", encoding="utf-8") as f:
        f.write(json.dumps(record, ensure_ascii=False) + "\n")

def harvester_loop():
    while True:
        harvest_once()
        time.sleep(HARVEST_INTERVAL_SEC)

# -------------------------------
# Optimize (Module 2)
# -------------------------------
def summarize(item) -> str:
    # Shop updates render as clean text, not raw JSON
    if isinstance(item, dict) and "update" in item:
        kind = html.escape(str(item.get("kind", "Update")))
        text = html.escape(str(item.get("update", "")))
        return f"<strong>{kind}:</strong> {text}"
    # make a short, safe, human-visible snippet
    txt = json.dumps(item, ensure_ascii=False)
    txt = html.escape(txt)
    if len(txt) > 240:
        txt = txt[:240] + "..."
    return txt

def build_feed():
    items = []
    if HARVEST_LOG.exists():
        with HARVEST_LOG.open("r", encoding="utf-8") as f:
            for line in f.readlines()[-400:]:  # last 400 records for input
                try:
                    obj = json.loads(line)
                except Exception:
                    obj = {"raw": line.strip()}
                items.append(obj)

    # dedupe by source+data snapshot for variety
    seen = set()
    optimized = []
    for obj in reversed(items):  # newest first
        key = json.dumps({"s": obj.get("source"), "d": obj.get("data")}, sort_keys=True)
        if key in seen:
            continue
        seen.add(key)
        optimized.append({
            "ts": obj.get("ts"),
            "source": obj.get("source"),
            "snippet": summarize(obj.get("data"))
        })
        if len(optimized) >= MAX_ITEMS_IN_FEED:
            break
    optimized.reverse()  # oldest → newest for display
    return optimized

def optimize_loop():
    while True:
        optimized = build_feed()
        with OPTIMIZED_FEED.open("w", encoding="utf-8") as f:
            json.dump(optimized, f, indent=2, ensure_ascii=False)
        time.sleep(OPTIMIZE_INTERVAL_SEC)

def load_feed():
    if OPTIMIZED_FEED.exists():
        try:
            return json.loads(OPTIMIZED_FEED.read_text(encoding="utf-8"))
        except Exception:
            return [{"snippet": "Feed parse error"}]
    return [{"snippet": "No data yet — harvesting has just started."}]

# -------------------------------
# Web (Module 3)
# -------------------------------
APP_TITLE = BIZ_NAME + " · Live Updates"
ADSENSE_CLIENT = os.environ.get("ADSENSE_CLIENT", "")  # e.g. ca-pub-XXXXXXXXXXXXXXXX
AD_UNIT_BLOCK = """
<!-- Example Ad Unit (replace with your AdSense unit) -->
<ins class="adsbygoogle"
     style="display:block"
     data-ad-format="auto"
     data-full-width-responsive="true"></ins>
<script>(adsbygoogle = window.adsbygoogle || []).push({});</script>
"""

HTML_TEMPLATE = """<!doctype html>
<html>
<head>
  <meta charset="utf-8">
  <title>{title}</title>
  <meta name="viewport" content="width=device-width, initial-scale=1">
  {adsense_script}
  <style>
    body {{ font-family: system-ui, Arial, sans-serif; max-width: 820px; margin: 0 auto; padding: 24px; }}
    .card {{ border: 1px solid #ddd; border-radius: 12px; padding: 12px 16px; margin: 12px 0; }}
    .ts {{ color:#666; font-size: 12px; }}
    .hdr {{ display:flex; align-items:center; gap:8px; }}
  </style>
</head>
<body>
  <div class="hdr">
    <h1 style="margin:0;">🌐 {title}</h1>
    <div style="flex:1"></div>
    <small>auto-updating</small>
  </div>

  <p>Fresh content generated by an autonomous agent. Page refresh pulls the latest optimized feed.</p>

  {ad_block}

  <div id="feed">
    {feed_items}
  </div>

  <hr>
  <p><small>Powered by Agent Mode. Last build: {now} UTC</small></p>
</body>
</html>"""

def render_feed_page():
    data = load_feed()

    items_html = []
    for entry in reversed(data):  # newest on top
        ts = html.escape(entry.get("ts") or "")
        src = entry.get("source") or ""
        src = BIZ_NAME if src == "shop-updates" else html.escape(src)
        snip = entry.get("snippet") or ""
        items_html.append(
            f"<div class='card'><div class='ts'>{ts} · {src}</div><div>{snip}</div></div>"
        )

    adsense_script = ""
    if ADSENSE_CLIENT:
        adsense_script = f'<script async src="https://pagead2.googlesyndication.com/pagead/js/adsbygoogle.js?client={ADSENSE_CLIENT}" crossorigin="anonymous"></script>'

    page = HTML_TEMPLATE.format(
        title=APP_TITLE,
        adsense_script=adsense_script,
        ad_block=AD_UNIT_BLOCK if ADSENSE_CLIENT else "",
        feed_items="\n".join(items_html),
        now=utcnow().strftime("%Y-%m-%d %H:%M:%S")
    )
    return page

app = Flask(__name__)

def serve_page(filename):
    path = BASE_DIR / filename
    if path.exists():
        return send_file(path)
    return Response(f"{filename} not found", status=404, mimetype="text/plain")

@app.get("/")
def index():
    # Landing page (Index.html) is the front door; the live feed is at /feed
    if (BASE_DIR / "Index.html").exists():
        return serve_page("Index.html")
    return Response(render_feed_page(), mimetype="text/html")

@app.get("/feed")
def feed():
    return Response(render_feed_page(), mimetype="text/html")

@app.get("/api/feed")
def api_feed():
    return jsonify(load_feed())

@app.get("/tools")
@app.get("/tools.html")
def tools():
    return serve_page("tools.html")

@app.get("/blog")
@app.get("/blog.html")
def blog():
    return serve_page("blog.html")

@app.get("/resources")
@app.get("/resources.html")
def resources():
    return serve_page("resources.html")

@app.get("/healthz")
def healthz():
    return Response("ok", mimetype="text/plain")

# -------------------------------
# Boot
# -------------------------------
_started = False
_start_lock = threading.Lock()

def start_background():
    # Start the harvester + optimizer exactly once, whether we are
    # run directly (python app.py) or served by gunicorn.
    global _started
    with _start_lock:
        if _started:
            return
        _started = True
    # Seed the feed with shop updates so the page has real business
    # content the moment it boots (hosts sleep and restart often).
    try:
        with HARVEST_LOG.open("a", encoding="utf-8") as f:
            for _ in range(5):
                f.write(json.dumps(shop_update_record(), ensure_ascii=False) + "\n")
        with OPTIMIZED_FEED.open("w", encoding="utf-8") as f:
            json.dump(build_feed(), f, indent=2, ensure_ascii=False)
    except Exception:
        pass
    threading.Thread(target=harvester_loop, daemon=True).start()
    threading.Thread(target=optimize_loop, daemon=True).start()

start_background()

def boot():
    # start web server (background threads already running)
    app.run(host="0.0.0.0", port=PORT, threaded=True)

if __name__ == "__main__":
    boot()
