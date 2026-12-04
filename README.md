# Silent System — Automated Feed Hub

A small Flask web service that runs itself:

1. **Harvest** — every minute it pulls a random item from free public APIs
   (cat facts, dog photos, advice slips, Chuck Norris jokes — no API keys).
2. **Optimize** — every two minutes it dedupes the harvest log into a clean
   feed of the 50 most recent unique items.
3. **Serve** — a landing page, a working budget-tracker tool, a blog view of
   the feed, a resources page, the raw live feed, and a JSON API.

## Pages

| Route | What it is |
|---|---|
| `/` | Landing page (`Index.html`) |
| `/tools` | Budget Tracker tool (saves entries in the browser) |
| `/blog` | Blog view of the live feed (auto-refreshes) |
| `/resources` | Links to the APIs and tools behind the site |
| `/feed` | The raw auto-updating feed page |
| `/api/feed` | The optimized feed as JSON |
| `/healthz` | Health check — returns `ok` |

## Run it locally

```bash
pip install -r requirements.txt
python app.py            # dev server on http://localhost:8080
# or, the way production runs it:
gunicorn app:app --bind 0.0.0.0:8080 --workers 1 --threads 4
```

Keep `--workers 1`: the harvester runs inside the app, and extra workers
would duplicate it and fight over the data files.

## Deploy on Render

This repo ships a `render.yaml` blueprint:

1. Push the repo to GitHub.
2. In Render: **New → Blueprint**, pick this repo, apply.
3. Render installs `requirements.txt` and starts the service with gunicorn.

## Environment variables

| Name | Default | Purpose |
|---|---|---|
| `PORT` | `8080` | Port the server listens on (Render sets this) |
| `DATA_DIR` | `data` | Where the harvest log and feed JSON are stored |
| `ADSENSE_CLIENT` | *(empty)* | e.g. `ca-pub-XXXXXXXXXXXXXXXX` — set it to turn on the AdSense block on the feed page |

## Notes

- On Render's free plan the filesystem is ephemeral and the service spins
  down when idle, so the feed starts fresh after a restart or spin-down.
  That's fine for this design — the harvester refills it within minutes.
- The old `api.publicapis.org` source was removed: that service shut down.
  All four current sources were verified live.
