#!/usr/bin/env python3
"""Elevate Mines render agent (runs on the Mac that has the footage and the Adobe apps).

Picks up edit jobs from two places:
  1. Directus collection ``render_jobs`` (status = queued)      -> created from Directus, n8n or Telegram
  2. A watch folder: drop a ``*.job.json`` into $EM_INBOX       -> handy for one-offs

For each job: plan the edit (emrender), build the routes (Premiere XML, After Effects JSX,
ffmpeg preview), open them in the Adobe apps if asked, upload the previews to Directus and
send them to Telegram for approval.

Config (env or ~/.elevate-agent.env):
  DIRECTUS_URL, DIRECTUS_TOKEN            job queue + file uploads
  TELEGRAM_BOT_TOKEN, TELEGRAM_CHAT_ID    optional notifications
  EM_INBOX   (default ~/ElevateMines/render-inbox)
  EM_OUTBOX  (default ~/ElevateMines/render-out)
  EM_WHISPER_DIR                          optional offline transcription model
  EM_AE_APP  (default "Adobe After Effects 2026"), EM_PR_APP (default "Adobe Premiere Pro 2026")
"""
from __future__ import annotations

import json
import os
import socket
import subprocess
import sys
import time
import traceback
import urllib.error
import urllib.parse
import urllib.request

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "render"))


def load_env():
    p = os.path.expanduser("~/.elevate-agent.env")
    if os.path.exists(p):
        for line in open(p):
            line = line.strip()
            if line and not line.startswith("#") and "=" in line:
                k, v = line.split("=", 1)
                os.environ.setdefault(k.strip(), v.strip().strip('"\''))


load_env()
D = os.environ.get("DIRECTUS_URL", "").rstrip("/")
DT = os.environ.get("DIRECTUS_TOKEN", "")
TG = os.environ.get("TELEGRAM_BOT_TOKEN", "")
TG_CHAT = os.environ.get("TELEGRAM_CHAT_ID", "")
INBOX = os.path.expanduser(os.environ.get("EM_INBOX", "~/ElevateMines/render-inbox"))
OUTBOX = os.path.expanduser(os.environ.get("EM_OUTBOX", "~/ElevateMines/render-out"))
AE_APP = os.environ.get("EM_AE_APP", "Adobe After Effects 2026")
PR_APP = os.environ.get("EM_PR_APP", "Adobe Premiere Pro 2026")
HOST = socket.gethostname()
POLL = int(os.environ.get("EM_POLL_SECONDS", "30"))


def log(*a):
    print(time.strftime("%Y-%m-%d %H:%M:%S"), *a, flush=True)


# ------------------------------------------------------------------ Directus
def dreq(method, path, body=None, raw=None, ctype="application/json"):
    data = raw if raw is not None else (json.dumps(body).encode() if body is not None else None)
    req = urllib.request.Request(D + path, data=data, method=method,
                                 headers={"Authorization": "Bearer " + DT, "Content-Type": ctype})
    with urllib.request.urlopen(req, timeout=120) as r:
        txt = r.read()
    return json.loads(txt).get("data") if txt else None


SCHEMA = {
    "collection": "render_jobs",
    "meta": {"icon": "movie", "note": "Edit jobs for the Mac render agent (Premiere / After Effects / ffmpeg)"},
    "schema": {},
    "fields": [
        {"field": "id", "type": "integer", "meta": {"hidden": True}, "schema": {"is_primary_key": True, "has_auto_increment": True}},
        {"field": "status", "type": "string", "schema": {"default_value": "queued"}, "meta": {"interface": "select-dropdown", "options": {"choices": [
            {"text": s, "value": s} for s in ("queued", "claimed", "planning", "building", "ready", "approved", "rejected", "failed")]}}},
        {"field": "title", "type": "string"},
        {"field": "brand", "type": "string"},
        {"field": "footage_dir", "type": "string", "meta": {"note": "Folder on the Mac, e.g. /Volumes/My Passport/Videos/xxx"}},
        {"field": "music", "type": "string", "meta": {"note": "Path on the Mac"}},
        {"field": "voiceovers", "type": "json", "meta": {"note": "List of VO paths on the Mac, in order"}},
        {"field": "routes", "type": "string", "schema": {"default_value": "premiere,aftereffects,ffmpeg"}},
        {"field": "open_in", "type": "string", "meta": {"note": "premiere, aftereffects or blank"}},
        {"field": "options", "type": "json", "meta": {"note": "Any planner options: breaks, topics, match_cuts, style, formats..."}},
        {"field": "outputs", "type": "json", "meta": {"interface": "input-code", "options": {"language": "json"}, "note": "Paths of the files the agent built"}},
        {"field": "preview_16x9", "type": "uuid", "meta": {"interface": "file", "special": ["file"]}},
        {"field": "preview_9x16", "type": "uuid", "meta": {"interface": "file", "special": ["file"]}},
        {"field": "agent", "type": "string"},
        {"field": "log", "type": "text"},
        {"field": "date_created", "type": "timestamp", "meta": {"special": ["date-created"]}},
        {"field": "date_updated", "type": "timestamp", "meta": {"special": ["date-updated"]}},
    ],
}


def ensure_schema():
    if not (D and DT):
        return False
    try:
        dreq("GET", "/collections/render_jobs")
        return True
    except urllib.error.HTTPError as e:
        if e.code not in (403, 404):
            raise
    log("creating Directus collection render_jobs")
    dreq("POST", "/collections", SCHEMA)
    for f in ("preview_16x9", "preview_9x16"):
        try:
            dreq("POST", "/relations", {"collection": "render_jobs", "field": f, "related_collection": "directus_files",
                                         "schema": {"on_delete": "SET NULL"}})
        except urllib.error.HTTPError as e:
            log("relation", f, e.code, e.read()[:200])
    return True


def upload_file(path, folder=None):
    bd = "em%d" % int(time.time() * 1000)
    name = os.path.basename(path)
    parts = b""
    if folder:
        parts += f'--{bd}\r\nContent-Disposition: form-data; name="folder"\r\n\r\n{folder}\r\n'.encode()
    parts += (f'--{bd}\r\nContent-Disposition: form-data; name="file"; filename="{name}"\r\nContent-Type: video/mp4\r\n\r\n').encode()
    body = parts + open(path, "rb").read() + f"\r\n--{bd}--\r\n".encode()
    return dreq("POST", "/files", raw=body, ctype="multipart/form-data; boundary=" + bd)["id"]


# ------------------------------------------------------------------ Telegram
def tg_send(text, video=None):
    if not (TG and TG_CHAT):
        return
    try:
        if video and os.path.getsize(video) < 48 * 1024 * 1024:
            bd = "tg%d" % int(time.time() * 1000)
            fields = {"chat_id": TG_CHAT, "caption": text[:1000], "supports_streaming": "true"}
            body = b"".join(f'--{bd}\r\nContent-Disposition: form-data; name="{k}"\r\n\r\n{v}\r\n'.encode() for k, v in fields.items())
            body += f'--{bd}\r\nContent-Disposition: form-data; name="video"; filename="{os.path.basename(video)}"\r\nContent-Type: video/mp4\r\n\r\n'.encode()
            body += open(video, "rb").read() + f"\r\n--{bd}--\r\n".encode()
            req = urllib.request.Request(f"https://api.telegram.org/bot{TG}/sendVideo", data=body,
                                         headers={"Content-Type": "multipart/form-data; boundary=" + bd})
        else:
            req = urllib.request.Request(f"https://api.telegram.org/bot{TG}/sendMessage",
                                         data=urllib.parse.urlencode({"chat_id": TG_CHAT, "text": text}).encode())
        urllib.request.urlopen(req, timeout=120).read()
    except Exception as e:
        log("telegram failed:", e)


# ------------------------------------------------------------------ jobs
def to_planner_job(j: dict) -> dict:
    opts = j.get("options") or {}
    jid = (j.get("title") or f"job{j.get('id', '')}").replace("/", "-").replace(" ", "_")[:60]
    job = {"id": jid, "brand": j.get("brand", ""), "footage_dir": j["footage_dir"], "music": j["music"],
           "voiceovers": j["voiceovers"], "whisper_dir": os.environ.get("EM_WHISPER_DIR")}
    job.update(opts)
    return job


def open_in_apps(outputs: dict, which: str):
    which = (which or "").lower()
    if "aftereffects" in which and outputs.get("aftereffects"):
        script = f'tell application "{AE_APP}" to DoScriptFile "{outputs["aftereffects"]}"'
        subprocess.run(["osascript", "-e", f'tell application "{AE_APP}" to activate', "-e", script], timeout=600)
    if "premiere" in which and outputs.get("premiere"):
        # Premiere converts an FCP XML into a new project when it is opened.
        subprocess.run(["open", "-a", PR_APP, outputs["premiere"]], timeout=60)


def run_job(j: dict, update=None) -> dict:
    from emrender.__main__ import build
    from emrender.planner import plan
    upd = update or (lambda **k: None)
    job = to_planner_job(j)
    out = os.path.join(OUTBOX, job["id"])
    upd(status="planning", agent=HOST)
    spec = plan(job)
    upd(status="building", log="planned %d shots, %d captions, %.1fs" % (len(spec.shots), len(spec.captions), spec.duration))
    routes = [r.strip() for r in (j.get("routes") or "premiere,aftereffects,ffmpeg").split(",") if r.strip()]
    res = build(spec, out, routes, preview=True)
    open_in_apps(res, j.get("open_in") or "")
    return {"outputs": res, "spec": spec}


def poll_directus():
    rows = dreq("GET", "/items/render_jobs?limit=1&sort=id&filter[status][_eq]=queued")
    if not rows:
        return False
    j = rows[0]
    dreq("PATCH", f"/items/render_jobs/{j['id']}", {"status": "claimed", "agent": HOST})
    upd = lambda **k: dreq("PATCH", f"/items/render_jobs/{j['id']}", k)
    log("job", j["id"], j.get("title"))
    try:
        r = run_job(j, upd)
        res, patch = r["outputs"], {"status": "ready", "outputs": r["outputs"]}
        for f in ("16x9", "9x16"):
            p = res.get(f"ffmpeg_{f}")
            if p and os.path.exists(p):
                patch[f"preview_{f}"] = upload_file(p)
        upd(**patch)
        tg_send(f"🎬 Edit ready: {j.get('title')} ({j.get('brand')})\nPremiere XML + AE script are in {os.path.dirname(res['spec'])}\n"
                f"Approve or reject job #{j['id']} in Directus.", res.get("ffmpeg_9x16") or res.get("ffmpeg_16x9"))
    except Exception:
        err = traceback.format_exc()[-3000:]
        log(err)
        upd(status="failed", log=err)
        tg_send(f"⚠️ Edit job #{j['id']} failed: {err.splitlines()[-1][:300]}")
    return True


def poll_inbox():
    os.makedirs(INBOX, exist_ok=True)
    for f in sorted(os.listdir(INBOX)):
        if not f.endswith(".job.json"):
            continue
        p = os.path.join(INBOX, f)
        done = p + ".done"
        os.replace(p, p + ".working")
        try:
            j = json.load(open(p + ".working"))
            r = run_job(j)
            json.dump(r["outputs"], open(done, "w"), indent=1)
            tg_send(f"🎬 Edit ready: {j.get('title', f)}", r["outputs"].get("ffmpeg_9x16") or r["outputs"].get("ffmpeg_16x9"))
        except Exception:
            open(p + ".failed", "w").write(traceback.format_exc())
        return True
    return False


def main():
    os.makedirs(OUTBOX, exist_ok=True)

    def connect():
        try:
            return ensure_schema()
        except urllib.error.HTTPError as e:
            log("Directus refused, watch-folder only for now:", e.code, e.read()[:400].decode(errors="replace"))
        except Exception as e:
            log("Directus not reachable, watch-folder only for now:", e)
        return False

    have_d = connect()
    last_try = time.time()
    log(f"agent up on {HOST}; inbox {INBOX}; directus {'on' if have_d else 'off'}")
    while True:
        if not have_d and time.time() - last_try > 300:      # keep retrying Directus every 5 min
            last_try = time.time()
            have_d = connect()
            if have_d:
                log("directus on")
        busy = False
        try:
            busy = poll_inbox() or (have_d and poll_directus())
        except Exception as e:
            log("poll error:", e)
        if not busy:
            time.sleep(POLL)


if __name__ == "__main__":
    if len(sys.argv) > 1 and sys.argv[1] == "once":     # run a single job file: agent.py once job.json
        print(json.dumps(run_job(json.load(open(sys.argv[2])))["outputs"], indent=1))
    else:
        main()
