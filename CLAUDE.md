# Stall-Tafel – Hinweise für Claude

Touchscreen-Tafel für den eigenen Pferdestall (Sattelkammer). Nutzer: Christian (Inhaber), Einsteller (Laien).

## Technik
- `server.py`: Python-Webserver (http.server), Port 8080, Daten in `data/data.json`.
  Admin-Aktionen stehen in `ADMIN_OPS` und brauchen die Admin-PIN.
- `web/index.html`: komplette Oberfläche (HTML/CSS/JS in einer Datei).
  `web/lib/qrcode.js` = QR-Bibliothek (MIT), `web/img/` = Banner und Hintergrundmuster.
- Läuft auf einem Xiaomi Poco Pad M1 (1280×800 quer) unter Termux + Fully Kiosk: `http://localhost:8080/?kiosk`.
  Tablet-IP im Stall-WLAN: 192.168.0.175. `install.sh` installiert und startet automatisch neu.
- Muss mit iOS 12 / altem Safari laufen: **kein** flex-`gap`, **kein** `?.` und **kein** `??`.

## Was die Tafel kann
- Übersicht: Stallbild mit Uhr und Wetter (Open-Meteo, Auetal), WLAN-Zugang (QR-Code), Schwarzes Brett,
  Entnahme buchen (Leinenstroh, Sack), Wintertaxi, Meine Seite (eigene PIN), Notfall, Abwesend, Heizung (Shelly).
- Pferde: Infos, Notfallnummern, Futter (morgens/abends).
- Offenstall/Stall (ohne PIN): 1 Ballen pro Tipp. Offenstall bekommt nur Heu, Stall Heu und Heulage.
  Jeder Ballen wird vom Bestand abgezogen.
- Admin (PIN): Bestand (Heu/Heulage +/− je 1 Ballen, Leinenstroh-Lieferung per Nummernfeld mit ENTER),
  Statistik (Monat/Jahr umschaltbar, 3 Kennzahlen mit Vorzeitraum, Verlauf je Sorte, Leinenstroh je Einsteller), Einstreu-Entnahmen je Einsteller, Einsteller, Abwesenheiten,
  Schwarzes Brett, Sammeltermine, Wintertaxi, Notfall-Infos, WLAN-Zugang, Bildschirmschoner,
  Push (ntfy), Nachtmodus, Rohrbegleitheizung, Sicherung.

## Wünsche von Christian
- Bestand +/− (Heu/Heulage) sind nur Zählkorrekturen, kein Verbrauch. Verbrauch = Buchungen Offenstall/Stall bzw. Entnahmen.
- Vor größeren Änderungen kurz nachfragen.
- Einfach halten, nichts Überflüssiges. Keine +5/+10-Knöpfe, nur − und +. Keine Abrechnung/Euro.
- Haptisch, touchfreundlich, möglichst keine Datums-/Zeiteingabe per Tastatur.
- Warme Farben (Holz, Leder, Creme), kräftig und nicht fade.
- Kein „Zu tun“, kein „Zuletzt gebucht“ im Bestand, keine Reichweiten-Schätzung („reicht noch …“).
- Nur einmal bestätigen, keine doppelten Nachfragen.

## Offen
- Online-Erreichbarkeit für Einsteller: Cloudflare-Konto ist angelegt, eigene Domain fehlt noch.
  Plan: Cloudflare Tunnel (cloudflared in Termux) + Cloudflare Access (Login per Mail-Code).
  Den WLAN-Knopf von außen ausblenden.
