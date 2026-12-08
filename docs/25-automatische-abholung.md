# 25 – Automatische Abholung des Mitschnitts

Der GPS-LoRa-Knoten (XIAO) schickt `log.csv` und `frames.bin` selbst an den Heimserver, sobald er geparkt im Heim-WLAN (Bad!IoT) ist. Der Server wertet die Fahrt automatisch aus.

```mermaid
flowchart LR
    X["GPS-LoRa (XIAO)<br/>Flash: log.csv, frames.bin"] -->|"geparkt + Heim-WLAN in Reichweite"| W["WLAN Bad!IoT"]
    W -->|"HTTP POST /api/upload (log, frames)<br/>Token, CRC32, in Stücken"| D["Decoder (Heimserver)<br/>fahrten/car/aktuell"]
    D -->|"/api/upload/done"| T["Schnappschuss + TRIGGER"]
    T --> P["systemd: fahrt-auswertung.path"]
    P --> A["scripts/fahrt_verarbeiten.sh<br/>Zusammenfassung + Auswertung"]
    A --> S["status.json -> Dashboard 'Mitschnitt-Abholung'"]
    D -->|"alles bestätigt"| C["XIAO löscht Aufzeichnung"]
```

## Ablauf
1. **Bedingung:** kein Fahren (unter 5 km/h seit 2 min), keine ITS-Pakete seit 30 s, neue Daten vorhanden, Heim-WLAN mit Signal besser als −88 dBm gefunden. Versuch höchstens alle 2 min; unterwegs wird nicht gesucht.
2. **Übertragen:** `log.csv` und `frames.bin` in Stücken bis 64 kB (`POST /api/upload/<log|frames>?off=<Position>&crc=<CRC32>`). Der Server hängt nur an, wenn die Position stimmt (sonst 409 mit seiner Größe, der Knoten macht dort weiter) und prüft die CRC (sonst 422). Der ITS-Strom wird während des Sendens weiter bedient.
3. **Abschluss:** `POST /api/upload/done` legt einen Schnappschuss unter `fahrten/<Zeit>-car/roh/` an. Eine systemd-Path-Unit startet die Auswertung.
4. **Löschen:** Nur wenn der Server genau den aktuellen Stand hat (nichts zwischendurch angehängt), löscht der Knoten die Aufzeichnung (`AUTO_CLEAR`, Standard an; mit `-DAUTO_CLEAR=0` aus). Die Rohdaten liegen dann auf dem Server.
5. **Auswertung:** `scripts/fahrt_zusammenfassung.py` (robust, ohne Positionen) und `scripts/auswertung_fahrt.py` (Karte/Bilder mit Sperrzone). Ergebnisse bleiben **privat** im Fahrtordner; die Zusammenfassung erscheint im Dashboard.

## Einrichtung
- **Server:** Token in `$ITS_DEPLOY/secrets/upload.token` (zufällig, nicht im Repo), `docker-compose.yml` bindet `fahrten/` und das Token ein. systemd: `scripts/fahrt-auswertung.path` und `.service` nach `/etc/systemd/system/` kopieren, `systemctl enable --now fahrt-auswertung.path`.
- **Knoten:** `secrets.h` enthält Server-IP (`CAR_UP_HOST`, im VLAN Bad!IoT erreichbar), Port und denselben Token. **WLAN-Name und Passwort** trägt man einmal auf der Statusseite (`http://192.168.4.1`, Formular unten) ein; sie liegen im NVS, nicht im Quelltext.
- Status des Knotens: `http://192.168.4.1/api/upload`; Status der Server-Seite: `/api/fahrt`.

## Log-Fix (v3)
`log.csv` schrieb alle 10 s eine Zeile, auch im Stand. In 11 Tagen waren das 68 869 Zeilen und 5,2 MB: der Flash lief voll, für `frames.bin` blieben 35 kB. Jetzt gibt es eine Zeile je 10 s nur bei Paketen, Sniffer-Fehlern, ungültigen Rahmen oder Bewegung (ab 3 km/h), sonst nur alle 5 min.

## Erste echte Fahrt (08.12.2026) und daraus folgende Änderungen
Die Fahrt kam vollständig an (7,5 h, 1254 Logzeilen mit GPS, 2580 Frames, 74 Fahrzeuge, bis 152 km/h; Löschen nach dem Upload funktionierte). Im Dashboard war sie trotzdem nicht zu sehen:
- **Ursache 1:** Danach lud der XIAO alle 2 min ein winziges Leerlauf-Log hoch. Jeder Upload erzeugte einen Schnappschuss, in den auch die alten Frames kopiert wurden (rund 4800 Ordner), und der Status zeigte nur den letzten.
- **Ursache 2:** Die Auswertung stürzte an drei Stellen ab (Logzeile mit Uhrzeit `2089-00-00` vor dem GPS-Zeitabgleich, unsignierte Frames ohne `sig`, Zertifikate ohne `ssp`).
- **Ursache 3:** Die Karte kannte nur Live-Daten per LoRa, nicht die Fahrt aus der Datei.

Änderungen:
- `done` ohne Frames und mit unter 20 kB Log ist Leerlauf: kein Schnappschuss, keine Auswertung, die Zeilen werden an `fahrten/<knoten>/leerlauf.csv` angehängt.
- `done` **verschiebt** `log.csv` und `frames.bin` aus `aktuell/` in den Schnappschuss. Es bleiben keine alten Frames für den nächsten liegen. Hat der Knoten nicht gelöscht, meldet der Server 409 und der Knoten sendet neu ab 0.
- `auswertung_fahrt.py` überspringt kaputte Zeilen und unsignierte Frames.
- Neue Schnittstelle `GET /api/fahrt/spur`: Spur der letzten Fahrt als `[lat, lon, km/h, Unixzeit, Pakete je 10 s]` (bis 5000 Punkte). Sie enthält Positionen und ist nur hinter 2FA gedacht.
- Karte: die Fahrt als Linie nach Geschwindigkeit (grau unter 10, blau ab 10, orange ab 50, rot ab 100 km/h), grüne Kreise bei empfangenen Paketen, Neuladen alle 5 min.
- Empfangene Fahrzeuge: `auswertung_fahrt.py` schreibt `auswertung/stationen.json` (je CAM: Station, Position, Zeit, RSSI, km/h, Typ, eigene Position); `GET /api/fahrt/stationen` liefert sie, die Karte zeichnet je Fahrzeug eine Spur und Punkte nach RSSI (grün stark, rot schwach). Privat, nur hinter 2FA, nicht im Repo.
- Aufräumen: alte Leerlauf-Schnappschüsse liegen unter `fahrten/_leerlauf/`.

Messwerte der ersten Fahrt: Reichweite Median 157 m, 90 % bis 522 m, maximal 1,5 km; RSSI Median −82 dBm; 48 % Empfangsfehler (`rx_err`), Ursache offen (siehe RTS/CTS und `uerr`).

## Sicherung
Der Stack ist Teil des täglichen Konfig-Backups von NUC-HA nach Gitea (Repo `nuc-ha`, App `ice-traffic-data`: Repo, `$ITS_DEPLOY`, systemd-Units `fahrt-auswertung.service` und `.path`). Der Ordner `fahrten/` (Positionen) und `*.pcap` sind ausgenommen. Geheimnisse ersetzt die Sicherung durch Platzhalter.

## Grenzen / nicht geprüft
- Getestet am 28.11.2026 mit dem echten XIAO am Schreibtisch (153 Byte) und am 08.12.2026 mit einer echten Fahrt (`frames.bin` 764 kB, Löschen nach dem Upload). **Nicht getestet:** Upload mehrerer MByte und das Verhalten bei hohem Paketstrom.
- Das Token wird im Klartext im IoT-VLAN übertragen (HTTP).
- Beim Übertragen kann der XIAO keine Pakete verlieren, solange nur wenig Verkehr ist; bei hohem Paketstrom unterwegs wird nicht gesendet.
