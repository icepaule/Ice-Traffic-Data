# 26 – SD-Karte als Mitschnitt-Speicher (Plan, Einkaufsliste)

**Stand: Plan. Nichts bestellt, nichts gebaut, nichts getestet.** Grund: Der interne Flash des XIAO fasst nur etwa 5,5 MB Mitschnitt (siehe [25](25-automatische-abholung.md)). Eine SD-Karte (16–32 GB) macht daraus praktisch unbegrenzt.

## Pinbelegung (geprüft)
Belegt laut Firmware (`firmware/lora-car-node/src/main.cpp`, LoRa funktioniert damit) und Seeed-Pinout:

| Funktion | GPIO | Pin am XIAO |
|---|---|---|
| LoRa SPI SCK / MISO / MOSI | 7 / 8 / 9 | D8 / D9 / D10 |
| LoRa NSS, DIO1, BUSY, RESET, RXEN | 41, 39, 40, 42, 38 | Lötpads/B2B-Stecker des Wio-SX1262 |
| GPS (Air530) RX / TX | 6 / 5 | D5 / D4 |
| Sniffer-Draht (Serial1 RX) | 44 | D7 |
| **frei** | **1, 2, 3, 4, 43** | **D0, D1, D2, D3, D6** |

Vorschlag: **eigener SPI-Bus** für die SD-Karte (so stört sie das LoRa-Modul nicht):

| SD-Modul | XIAO | GPIO |
|---|---|---|
| SCK | D0 | 1 |
| MISO | D1 | 2 |
| MOSI | D3 | 4 |
| CS | D6 | 43 |
| VCC | 3V3 | – |
| GND | GND | – |

D2 (GPIO 3) lasse ich frei, weil GPIO 3 ein Strapping-Pin des ESP32-S3 ist (kann den Start beeinflussen). Das Pinout der Wio-SX1262-Platine selbst habe ich nicht auf der Seeed-Seite nachgelesen; die Aussage „D0–D3 und D6 sind frei“ stützt sich auf die Firmware, die das Funkmodul nachweislich betreibt.

```mermaid
flowchart LR
    X["XIAO ESP32S3<br/>D0 SCK, D1 MISO, D3 MOSI, D6 CS, 3V3, GND"] --- S["microSD-Modul<br/>3,3 V, SPI"]
    S --- K[("microSD 16-32 GB<br/>FAT32")]
```

## Einkaufsliste
Preise sind grobe Schätzungen, nicht geprüft.

| Teil | Hinweis | ca. Preis |
|---|---|---|
| microSD-Modul, SPI, **3,3 V** | ohne 5-V-Pegelwandler (sonst Probleme mit 3,3-V-Logik); möglichst kompakte Platine (die Standard-Module sind ca. 24 x 42 mm, im Gehäuse eng) | 3–8 € |
| microSD-Karte, **16 oder 32 GB, FAT32**, „High Endurance“ oder „Industrial“ | größer als 32 GB (exFAT) kann die Firmware nicht; Temperaturbereich im Auto beachten | 8–15 € |
| Dupont-Kabel oder dünne Litze (6 Adern, kurz) | oder direkt löten | 2 € |
| (optional) Stiftleiste/Buchsenleiste für XIAO | falls XIAO-Pads bisher ohne Leiste | 1–2 € |

## Arbeitsschritte (nicht begonnen)
1. Modul anschließen, mit einem kleinen Testprogramm Karte lesen und schreiben.
2. Firmware: `frames.bin` und `log.csv` auf die Karte statt in den Flash; alle 60 s `flush`, bei Stromverlust geht höchstens die letzte Minute verloren; sauberes Schließen beim Abholen.
3. Abholung wie bisher per WLAN (Dateien von der Karte lesen).
4. Gehäuse v0.4: Platz für das Modul und Zugang zur Karte.
5. Test mit dem C5 (`burst`) und einer Fahrt, bevor der Flash-Pfad ersetzt wird.

## Risiken
- FAT bei Stromausfall: bei abruptem Trennen kann die Datei beschädigt werden (Gegenmaßnahme: regelmäßiges Sichern).
- Karte im Auto bei Hitze und Vibration: Industriekarte nehmen.
- Das Gehäuse hat wenig freien Platz; ein kompaktes Modul ist wichtig.
- Ob SD-Schreiben tatsächlich keine UART-Aussetzer mehr verursacht (der Flash-Cache bleibt aktiv), ist eine Vermutung und noch nicht gemessen.
