#!/usr/bin/env python3
"""Robuste Kurzauswertung einer abgeholten Fahrt (log.csv + frames.bin) OHNE Positionen: Zeitraum, Fahrtzeit, Pakete, Feldstaerke.
    python scripts/fahrt_zusammenfassung.py ROHDATEN AUSGABE"""
import collections, csv, json, os, sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "decoder"))
from its_decoder import gn, itsfile, schemas  # noqa: E402


def main(roh, out):
    os.makedirs(out, exist_ok=True)
    z = {}
    p = os.path.join(roh, "log.csv")
    if os.path.exists(p):
        rows = [r for r in csv.reader(open(p)) if len(r) >= 13]
        t = [r for r in rows if r[0]]
        num = lambda r, i: int(r[i]) if r[i].lstrip("-").isdigit() else 0  # noqa: E731
        mv = [r for r in t if num(r, 5) >= 10]
        z["log"] = {"zeilen": len(rows), "von": t[0][0] if t else None, "bis": t[-1][0] if t else None,
                    "zeilen_ab_10kmh": len(mv), "max_kmh": max([num(r, 5) for r in t] or [0]),
                    "cam": sum(num(r, 7) for r in rows), "denm": sum(num(r, 8) for r in rows), "spatem": sum(num(r, 9) for r in rows),
                    "mapem": sum(num(r, 10) for r in rows), "signiert": sum(num(r, 11) for r in rows), "sonstige": sum(num(r, 12) for r in rows),
                    "rx_err": sum(num(r, 16) for r in rows if len(r) > 16), "unicast": sum(num(r, 17) for r in rows if len(r) > 17),
                    "verworfen": sum(num(r, 18) for r in rows if len(r) > 18), "ungueltig": sum(num(r, 19) for r in rows if len(r) > 19)}
    p = os.path.join(roh, "frames.bin")
    if os.path.exists(p):
        S = schemas.load()
        recs = list(itsfile.read_file(p))
        types, macs, rssi = collections.Counter(), set(), []
        sec = 0
        for r in recs:
            g = gn.parse_frame(r.data, S.get("SEC"))
            types[g.msg_type or "?"] += 1
            sec += bool(g.secured)
            macs.add(g.src_mac)
            if getattr(r, "rssi", None) not in (None, 127):
                rssi.append(r.rssi)
        z["frames"] = {"anzahl": len(recs), "typen": dict(types), "signiert": sec, "absender": len(macs),
                       "rssi_min": min(rssi) if rssi else None, "rssi_max": max(rssi) if rssi else None,
                       "rssi_mittel": round(sum(rssi) / len(rssi), 1) if rssi else None}
    json.dump(z, open(os.path.join(out, "zusammenfassung.json"), "w"), indent=1, ensure_ascii=False)
    print(json.dumps(z, indent=1, ensure_ascii=False))


if __name__ == "__main__":
    main(sys.argv[1], sys.argv[2])
