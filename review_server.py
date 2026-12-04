#!/usr/bin/env python3
"""
review_server.py — tiny local server for reviewing / editing clusters.json
in the browser (serves review.html and a small JSON API). Pure stdlib.

Usage
-----
  python3 review_server.py --data clusters.json
  python3 review_server.py --data clusters.json --port 8777 --no-open

API
---
  GET  /                -> review.html
  GET  /api/data        -> the whole clusters.json
  POST /api/data        -> overwrite clusters.json (atomic, keeps backups)
  POST /api/export      -> write clusters_export.json + clusters_export.csv
  GET  /api/meta        -> {path, mtime, size}
  GET  /api/explorer    -> clusters_meta.json (read-only, for the explorer)
  GET  /explorer/       -> Vue explorer UI (built into explorer/dist)
  GET  /api/reports/... -> reports/index.json and monthly|weekly|daily report JSON (read-only)
  GET  /experiment      -> linkage experiment viewer (experiment/viewer.html)
  GET  /experiment/hybrid -> hybrid linkage experiment (experiment/hybrid.html)
  GET  /api/experiment/... -> experiment/results/*.json (read-only)

Backups of every save land in <data>.backups/ (last 30 kept).
"""

from __future__ import annotations

import argparse
import csv
import json
import os
import shutil
import sys
import threading
import time
import webbrowser
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

import storage

HERE = os.path.dirname(os.path.abspath(__file__))
HTML_FILE = os.path.join(HERE, "review.html")
LOCK = threading.Lock()
DATA_PATH = "clusters.json"
META_PATH = "clusters_meta.json"
EXPLORER_DIST = os.path.join(HERE, "explorer", "dist")
REPORTS_DIR = os.path.join(HERE, "reports")
EXPERIMENT_DIR = os.path.join(HERE, "experiment")
EXPLORER_TYPES = {
    ".html": "text/html; charset=utf-8", ".js": "text/javascript; charset=utf-8",
    ".css": "text/css; charset=utf-8", ".svg": "image/svg+xml", ".json": "application/json",
    ".png": "image/png", ".ico": "image/x-icon", ".woff2": "font/woff2",
}
MAX_BACKUPS = 30
# EXPLORER_ONLY=1 (e.g. on Render): serve only the read-only explorer — "/" redirects to
# /explorer/, and the review tool, its save/export API and the experiment pages are off.
EXPLORER_ONLY = os.environ.get("EXPLORER_ONLY", "").strip().lower() in ("1", "true", "yes", "on")
PUBLIC_PREFIXES = ("/explorer/", "/api/explorer", "/api/reports/", "/healthz")


# --------------------------------------------------------------------------

def backup_dir() -> str:
    d = os.path.abspath(DATA_PATH) + ".backups"
    os.makedirs(d, exist_ok=True)
    return d


def save_data(payload: dict) -> dict:
    """Atomic write + rolling backup. Returns small status dict."""
    with LOCK:
        if os.path.exists(DATA_PATH):
            bd = backup_dir()
            stamp = time.strftime("%Y%m%d-%H%M%S")
            try:
                shutil.copy2(DATA_PATH, os.path.join(bd, f"clusters-{stamp}.json"))
            except Exception as exc:  # noqa: BLE001
                print(f"  ! backup failed: {exc}", file=sys.stderr)
            files = sorted(os.listdir(bd))
            for old in files[:-MAX_BACKUPS]:
                try:
                    os.remove(os.path.join(bd, old))
                except OSError:
                    pass

        payload["saved_at"] = time.strftime("%Y-%m-%dT%H:%M:%S")
        payload["tags"] = sorted({t for c in payload.get("clusters", [])
                                  for t in (c.get("tags") or [])})
        clusters = payload.get("clusters", [])
        multi = sum(1 for c in clusters if len(c.get("member_keys", [])) > 1)
        payload.setdefault("stats", {})
        payload["stats"].update({
            "clusters": len(clusters),
            "multi_member_clusters": multi,
            "singletons": len(clusters) - multi,
            "approved": sum(1 for c in clusters if c.get("status") == "approved"),
            "rejected": sum(1 for c in clusters if c.get("status") == "rejected"),
        })

        tmp = DATA_PATH + ".tmp"
        with open(tmp, "w", encoding="utf-8") as fh:
            json.dump(payload, fh, ensure_ascii=False, indent=1)
        os.replace(tmp, DATA_PATH)
        size = os.path.getsize(DATA_PATH)
    print(f"  saved {DATA_PATH} ({size/1024:.0f} KB, {len(clusters)} clusters)")
    return {"ok": True, "saved_at": payload["saved_at"], "bytes": size}


def export_data(payload: dict) -> dict:
    """Write a flat export: one JSON of supergroups + one member-level CSV."""
    base = os.path.splitext(os.path.abspath(DATA_PATH))[0]
    members = payload.get("members", {})
    clusters = payload.get("clusters", [])

    groups: dict[str, list] = {}
    for c in clusters:
        if c.get("status") == "rejected":
            continue
        for t in (c.get("tags") or ["(untagged)"]):
            groups.setdefault(t, []).append({
                "cluster_id": c.get("id"),
                "canonical_text": c.get("canonical_text", ""),
                "status": c.get("status", "pending"),
                "size": len(c.get("member_keys", [])),
            })

    jpath = base + "_export.json"
    with open(jpath, "w", encoding="utf-8") as fh:
        json.dump({
            "exported_at": time.strftime("%Y-%m-%dT%H:%M:%S"),
            "source": os.path.basename(DATA_PATH),
            "supergroups": [
                {"tag": t, "clusters": sorted(v, key=lambda x: -x["size"])}
                for t, v in sorted(groups.items(), key=lambda kv: (-len(kv[1]), kv[0]))
            ],
        }, fh, ensure_ascii=False, indent=1)

    cpath = base + "_export.csv"
    cols = ["cluster_id", "cluster_status", "tags", "canonical_text", "excluded",
            "file", "ref_id", "topic_id", "topic_name", "method_code", "method_name",
            "score", "categories", "text"]
    with open(cpath, "w", encoding="utf-8", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=cols)
        w.writeheader()
        for c in clusters:
            for k in c.get("member_keys", []):
                m = members.get(k)
                if not m:
                    continue
                w.writerow({
                    "cluster_id": c.get("id"),
                    "cluster_status": c.get("status", "pending"),
                    "tags": "|".join(c.get("tags") or []),
                    "canonical_text": c.get("canonical_text", ""),
                    "excluded": bool(m.get("excluded")),
                    "file": m.get("file", ""),
                    "ref_id": m.get("ref_id", ""),
                    "topic_id": m.get("topic_id", ""),
                    "topic_name": m.get("topic_name", ""),
                    "method_code": m.get("method_code", ""),
                    "method_name": m.get("method_name", ""),
                    "score": m.get("score"),
                    "categories": "|".join(str(x) for x in (m.get("categories") or [])),
                    "text": m.get("text", ""),
                })
    print(f"  exported {jpath} and {cpath}")
    return {"ok": True, "json": jpath, "csv": cpath}


# --------------------------------------------------------------------------

_explorer_cache: dict = {}
CACHE_SECONDS = 60


def explorer_bytes() -> bytes | None:
    """Explorer JSON from storage (database in live mode, else the local file),
    cached until the data changes."""
    if not storage.is_live() or os.path.abspath(META_PATH) != storage.DEFAULT_META:
        if not os.path.exists(META_PATH):
            return None
        with open(META_PATH, "rb") as fh:
            return fh.read()
    hit = _explorer_cache.get("explorer")
    if hit and time.time() - hit[2] < CACHE_SECONDS:      # re-check the database at most once a minute
        return hit[1]
    version = storage.explorer_version()
    if hit and hit[0] == version:
        _explorer_cache["explorer"] = (version, hit[1], time.time())
        return hit[1]
    data = storage.load_explorer()
    if data is None:
        return None
    body = json.dumps(data, ensure_ascii=False).encode("utf-8")
    _explorer_cache["explorer"] = (version, body, time.time())
    return body


def report_bytes(kind: str, period: str) -> bytes | None:
    """One report, cached for CACHE_SECONDS in live mode (each database round trip is slow)."""
    key = (kind, period)
    hit = _explorer_cache.get(key)
    if storage.is_live() and hit and time.time() - hit[1] < CACHE_SECONDS:
        return hit[0]
    report = storage.load_report(kind, period)
    body = None if report is None else json.dumps(report, ensure_ascii=False).encode("utf-8")
    _explorer_cache[key] = (body, time.time())
    return body


class Handler(BaseHTTPRequestHandler):
    server_version = "ClaimReview/1.0"

    def log_message(self, fmt, *a):  # quieter log
        if self.path.startswith("/api/") and self.command == "POST":
            print(f"  {self.command} {self.path}")

    # -- helpers --
    def _send(self, code: int, body: bytes, ctype: str):
        self.send_response(code)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        try:
            self.wfile.write(body)
        except (BrokenPipeError, ConnectionResetError):
            pass

    def _json(self, obj, code=200):
        self._send(code, json.dumps(obj, ensure_ascii=False).encode("utf-8"),
                   "application/json; charset=utf-8")

    def _read_body(self):
        n = int(self.headers.get("Content-Length") or 0)
        raw = b""
        while len(raw) < n:
            chunk = self.rfile.read(min(1 << 20, n - len(raw)))
            if not chunk:
                break
            raw += chunk
        return json.loads(raw.decode("utf-8")) if raw else {}

    # -- routes --
    def do_GET(self):
        path = self.path.split("?")[0]
        if path == "/healthz":
            return self._json({"ok": True, "storage": storage.describe()})
        if EXPLORER_ONLY:
            if path in ("/", "/index.html", "/explorer"):
                self.send_response(302)
                self.send_header("Location", "/explorer/")
                self.end_headers()
                return None
            if not path.startswith(PUBLIC_PREFIXES):
                return self._send(404, b"not found", "text/plain; charset=utf-8")
        if path in ("/", "/index.html", "/review.html"):
            if not os.path.exists(HTML_FILE):
                return self._send(500, b"review.html not found next to review_server.py",
                                  "text/plain; charset=utf-8")
            with open(HTML_FILE, "rb") as fh:
                return self._send(200, fh.read(), "text/html; charset=utf-8")
        if path == "/api/data":
            if not os.path.exists(DATA_PATH):
                return self._json({"error": f"{DATA_PATH} not found — run build_clusters.py first"}, 404)
            with LOCK, open(DATA_PATH, "rb") as fh:
                return self._send(200, fh.read(), "application/json; charset=utf-8")
        if path == "/api/meta":
            if not os.path.exists(DATA_PATH):
                return self._json({"error": "missing"}, 404)
            st = os.stat(DATA_PATH)
            return self._json({"path": os.path.abspath(DATA_PATH),
                               "mtime": st.st_mtime, "size": st.st_size})
        if path == "/api/explorer":
            try:
                body = explorer_bytes()
            except Exception as exc:  # noqa: BLE001
                return self._json({"error": f"explorer data unavailable from {storage.describe()}: {exc}"}, 503)
            if body is None:
                return self._json({"error": f"no explorer data in {storage.describe()} — run build_meta.py "
                                            "(live: or migrate_db.py)"}, 404)
            return self._send(200, body, "application/json; charset=utf-8")
        if path == "/explorer":
            self.send_response(301)
            self.send_header("Location", "/explorer/")
            self.end_headers()
            return None
        if path.startswith("/explorer/"):
            return self._send_explorer_file(path[len("/explorer/"):] or "index.html")
        if path.startswith("/api/reports/"):
            rel = path[len("/api/reports/"):]
            parts = rel[:-5].split("/") if rel.endswith(".json") else []
            try:
                kind, period = (("index", "") if parts == ["index"] else tuple(parts)) if len(parts) in (1, 2) else ("", "")
                storage.report_path(kind, period)              # validates kind/period (no path tricks)
                body = report_bytes(kind, period)
            except ValueError:
                return self._json({"error": "bad report path"}, 404)
            except Exception as exc:  # noqa: BLE001
                return self._json({"error": f"reports unavailable from {storage.describe()}: {exc}"}, 503)
            if body is None:
                return self._json({"error": "report not found — run build_reports.py"}, 404)
            return self._send(200, body, "application/json; charset=utf-8")
        if path in ("/experiment", "/experiment/", "/experiment/hybrid", "/experiment/hybrid/"):
            page = os.path.join(EXPERIMENT_DIR, "hybrid.html" if "hybrid" in path else "viewer.html")
            if os.path.isfile(page):
                with open(page, "rb") as fh:
                    return self._send(200, fh.read(), "text/html; charset=utf-8")
        if path.startswith("/api/experiment/"):
            root = os.path.realpath(os.path.join(EXPERIMENT_DIR, "results"))
            target = os.path.realpath(os.path.join(root, path[len("/api/experiment/"):]))
            if target.startswith(root + os.sep) and target.endswith(".json") and os.path.isfile(target):
                with open(target, "rb") as fh:
                    return self._send(200, fh.read(), "application/json; charset=utf-8")
            return self._json({"error": "result not found — run experiment/complete_linkage.py"}, 404)
        return self._send(404, b"not found", "text/plain; charset=utf-8")

    def _send_explorer_file(self, rel: str):
        root = os.path.realpath(EXPLORER_DIST)
        target = os.path.realpath(os.path.join(root, rel))
        if not target.startswith(root + os.sep) or not os.path.isfile(target):
            if not os.path.isfile(os.path.join(root, "index.html")):
                return self._send(404, b"explorer not built: run `npm install && npm run build` in explorer/",
                                  "text/plain; charset=utf-8")
            return self._send(404, b"not found", "text/plain; charset=utf-8")
        ctype = EXPLORER_TYPES.get(os.path.splitext(target)[1].lower(), "application/octet-stream")
        with open(target, "rb") as fh:
            return self._send(200, fh.read(), ctype)

    def do_POST(self):
        path = self.path.split("?")[0]
        if EXPLORER_ONLY:                                  # read-only deployment: no saving or exporting
            return self._json({"ok": False, "error": "read-only deployment"}, 403)
        try:
            body = self._read_body()
        except Exception as exc:  # noqa: BLE001
            return self._json({"ok": False, "error": f"bad JSON: {exc}"}, 400)

        if path == "/api/data":
            if not isinstance(body, dict) or "clusters" not in body or "members" not in body:
                return self._json({"ok": False, "error": "payload must contain clusters and members"}, 400)
            try:
                return self._json(save_data(body))
            except Exception as exc:  # noqa: BLE001
                return self._json({"ok": False, "error": str(exc)}, 500)

        if path == "/api/export":
            try:
                payload = body if body.get("clusters") else json.load(open(DATA_PATH, encoding="utf-8"))
                if body.get("clusters"):
                    save_data(body)
                return self._json(export_data(payload))
            except Exception as exc:  # noqa: BLE001
                return self._json({"ok": False, "error": str(exc)}, 500)

        return self._json({"ok": False, "error": "unknown endpoint"}, 404)


def main() -> int:
    global DATA_PATH, META_PATH
    ap = argparse.ArgumentParser(description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--data", default="clusters.json", help="clusters.json produced by build_clusters.py")
    ap.add_argument("--meta", help="clusters_meta.json for the explorer "
                                   "(default: clusters_meta.json next to --data)")
    ap.add_argument("--port", type=int, default=int(os.environ.get("PORT", 8777)),
                    help="default: $PORT (set by Render) or 8777")
    ap.add_argument("--host", default=os.environ.get("HOST", "127.0.0.1"),
                    help="default: $HOST or 127.0.0.1 (use 0.0.0.0 on Render)")
    ap.add_argument("--no-open", action="store_true", help="don't open a browser tab")
    args = ap.parse_args()

    DATA_PATH = os.path.abspath(os.path.expanduser(args.data))
    if not os.path.exists(DATA_PATH):
        print(f"warning: {DATA_PATH} does not exist yet — run build_clusters.py first",
              file=sys.stderr)
    META_PATH = os.path.abspath(os.path.expanduser(
        args.meta or os.path.join(os.path.dirname(DATA_PATH), "clusters_meta.json")))

    url = f"http://{args.host}:{args.port}/"
    srv = ThreadingHTTPServer((args.host, args.port), Handler)
    if EXPLORER_ONLY:
        print("mode          ->  EXPLORER_ONLY (read-only explorer; review tool and saving are off)")
    print(f"claim review  ->  {url}")
    print(f"explorer      ->  {url}explorer/")
    print(f"data file     ->  {DATA_PATH}")
    print(f"explorer data ->  {storage.describe() if os.path.abspath(META_PATH) == storage.DEFAULT_META else META_PATH}")
    print("ctrl-c to stop\n")
    if storage.is_live():                       # first database load is slow: do it before the first visitor
        threading.Thread(target=explorer_bytes, daemon=True).start()
    if not args.no_open:
        threading.Timer(0.6, lambda: webbrowser.open(url)).start()
    try:
        srv.serve_forever()
    except KeyboardInterrupt:
        print("\nbye")
    finally:
        srv.server_close()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
