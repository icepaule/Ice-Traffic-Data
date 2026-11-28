"""Abholung des Auto-Mitschnitts: der XIAO schickt log.csv und frames.bin selbst, sobald er im WLAN Bad!IoT ist.

Ablauf (siehe docs/25-automatische-abholung.md):
  POST /api/upload/<log|frames>?off=N&crc=HEX   Body = Bytes ab Position N der Geraetedatei
       -> haengt an FAHRTEN/<knoten>/aktuell/<datei> an (nur wenn N == bisherige Groesse; sonst 409 + Groesse), prueft CRC32
  POST /api/upload/done                          -> Schnappschuss von aktuell/ nach FAHRTEN/<zeitstempel>/ + Datei TRIGGER fuer die Auswertung
  GET  /api/fahrt                                -> Status der letzten Abholung/Auswertung (ohne Positionen)
Schutz: Token im Header X-Token (UPLOAD_TOKEN oder Datei UPLOAD_TOKEN_FILE). Ohne Token ist der Endpunkt aus."""
import hmac
import json
import os
import re
import shutil
import time
import zlib

from flask import jsonify, request

FAHRTEN = os.environ.get("FAHRTEN_DIR", "/fahrten")
MAX_BYTES = 16 * 1024 * 1024
KINDS = {"log": "log.csv", "frames": "frames.bin"}


def _token():
    t = os.environ.get("UPLOAD_TOKEN", "")
    f = os.environ.get("UPLOAD_TOKEN_FILE")
    if not t and f and os.path.exists(f):
        t = open(f).read().strip()
    return t


def _auth():
    t = _token()
    return bool(t) and hmac.compare_digest(request.headers.get("X-Token", ""), t)


def _node():
    n = request.headers.get("X-Node", "car")
    return n if re.fullmatch(r"[a-z0-9_-]{1,16}", n) else None


def status_path():
    return os.path.join(FAHRTEN, "status.json")


def write_status(**kw):
    os.makedirs(FAHRTEN, exist_ok=True)
    s = read_status()
    s.update(kw)
    tmp = status_path() + ".tmp"
    json.dump(s, open(tmp, "w"))
    os.replace(tmp, status_path())


def read_status():
    try:
        return json.load(open(status_path()))
    except (OSError, ValueError):
        return {}


def register(app):
    @app.post("/api/upload/<kind>")
    def upload(kind):
        if not _auth():
            return jsonify(error="token"), 403
        node = _node()
        if node is None:
            return jsonify(error="node"), 400
        cur = os.path.join(FAHRTEN, node, "aktuell")
        os.makedirs(cur, exist_ok=True)
        if kind == "done":
            return _done(node, cur)
        if kind not in KINDS:
            return jsonify(error="kind"), 404
        path = os.path.join(cur, KINDS[kind])
        size = os.path.getsize(path) if os.path.exists(path) else 0
        try:
            off = int(request.args.get("off", "0"))
            crc = int(request.args.get("crc", "0"), 16)
        except ValueError:
            return jsonify(error="args"), 400
        if off == 0 and size > 0 and request.args.get("restart") == "1":
            os.replace(path, path + "." + time.strftime("%Y%m%d-%H%M%S"))   # Geraet wurde geleert: alte Daten behalten
            size = 0
        if off != size:
            return jsonify(error="offset", size=size), 409
        body = request.get_data(cache=False)
        if len(body) > MAX_BYTES or size + len(body) > 4 * MAX_BYTES:
            return jsonify(error="zu gross"), 413
        if zlib.crc32(body) & 0xFFFFFFFF != crc:
            return jsonify(error="crc", size=size), 422
        with open(path, "ab") as f:
            f.write(body)
            f.flush()
            os.fsync(f.fileno())
        write_status(letzter_upload=time.time(), knoten=node, **{kind + "_bytes": size + len(body)})
        return jsonify(ok=True, size=size + len(body))

    def _done(node, cur):
        files = [f for f in KINDS.values() if os.path.exists(os.path.join(cur, f))]
        if not files:
            return jsonify(error="leer"), 409
        stamp = time.strftime("%Y%m%d-%H%M%S")
        dst = os.path.join(FAHRTEN, stamp + "-" + node)
        os.makedirs(os.path.join(dst, "roh"))
        for f in files:
            shutil.copy2(os.path.join(cur, f), os.path.join(dst, "roh", f))
        open(os.path.join(dst, "TRIGGER"), "w").write(stamp)
        write_status(fahrt=stamp + "-" + node, stand="abgeholt", abgeholt=time.time())
        return jsonify(ok=True, fahrt=stamp + "-" + node)

    @app.get("/api/fahrt")
    def fahrt():
        s = read_status()
        return jsonify({k: s.get(k) for k in ("fahrt", "stand", "abgeholt", "letzter_upload", "log_bytes", "frames_bytes", "auswertung", "fehler")})
