#!/usr/bin/env bash
# Wertet abgeholte Fahrten aus (Ordner mit Datei TRIGGER unter $ITS_DEPLOY/fahrten). Aufruf durch systemd (fahrt-auswertung.path).
# Ergebnisse bleiben PRIVAT im Fahrtordner (auswertung/); Rohdaten nie ins Repo.
set -u
DEPLOY="${ITS_DEPLOY:-/opt/ice-traffic-data}"; REPO="${ITS_REPO:-/root/Ice-Traffic-Data}"
VENV="$DEPLOY/venv"
[ -x "$VENV/bin/python" ] || { python3 -m venv "$VENV" && "$VENV/bin/pip" install -q -r "$REPO/decoder/requirements.txt" matplotlib; }
for t in "$DEPLOY"/fahrten/*/TRIGGER; do
  [ -e "$t" ] || continue
  d="$(dirname "$t")"; n="$(basename "$d")"
  mv "$t" "$d/LAEUFT"
  mkdir -p "$d/auswertung"
  "$VENV/bin/python" "$REPO/scripts/fahrt_zusammenfassung.py" "$d/roh" "$d/auswertung" >"$d/auswertung/zusammenfassung.log" 2>&1; rc=$?
  # Karte/Bilder mit Sperrzone: kann bei reinen Standdaten scheitern (alles in der Sperrzone) - dann bleibt die Zusammenfassung
  "$VENV/bin/python" "$REPO/scripts/auswertung_fahrt.py" "$d/roh" "$d/auswertung" --pcap "$d/auswertung/frames.pcap" >"$d/auswertung/auswertung.log" 2>&1
  mv "$d/LAEUFT" "$d/FERTIG"
  "$VENV/bin/python" - "$DEPLOY/fahrten/status.json" "$n" "$rc" "$d/auswertung/zusammenfassung.json" <<'PY'
import json,sys,time
p,n,rc,z=sys.argv[1:5]
try: s=json.load(open(p))
except Exception: s={}
s.update(fahrt=n,stand="ausgewertet" if rc=="0" else "Fehler",fertig=time.time())
try: s["auswertung"]=json.load(open(z))
except Exception: pass
json.dump(s,open(p+".tmp","w")); __import__("os").replace(p+".tmp",p)
PY
done
