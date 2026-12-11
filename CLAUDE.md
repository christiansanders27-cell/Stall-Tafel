# Stall-Tafel – Hinweise für Claude

Touchscreen-Tafel für den eigenen Pferdestall (Sattelkammer). Nutzer: Christian (Inhaber), Einsteller (Laien).

## Technik
- `server.py`: Python-Webserver (http.server), Port 8080, Daten in `data/data.json`.
  Admin-Aktionen stehen in `ADMIN_OPS` und brauchen die Admin-PIN.
- `web/index.html`: komplette Oberfläche (HTML/CSS/JS in einer Datei).
  `web/lib/qrcode.js` = QR-Bibliothek (MIT), `web/img/` = Banner und Hintergrundmuster.
- Läuft auf einem Xiaomi Poco Pad M1 (1280×800 quer) unter Termux + Fully Kiosk: `http://localhost:8080/?kiosk`.
  Tablet im StallWLAN (FritzBox), IP per Reservierung im Router – NICHT statisch am Tablet. `install.sh` installiert und startet neu.
- Updates: dieses Repo (GitHub, öffentlich). `version.txt` hochzählen und auf `main` pushen → Tafel zeigt im Admin „Update verfügbar“ (Update-Knopf, Rückgängig möglich). Keine Daten/Geheimnisse ins Repo.
- Muss mit iOS 12 / altem Safari laufen: **kein** flex-`gap`, **kein** `?.` und **kein** `??`.

## Was die Tafel kann
- Übersicht: Stallbild (wechselt nach Jahreszeit/Wetter/Weihnachten, `web/img/szene/`), Uhr, Wetter + Reitwetter (Open-Meteo),
  Nachrichtenband, Schwarzes Brett (Aushänge mit Datum/Absender, Abstimmungen, Wunschbox), Leinenstroh buchen (eigene PIN),
  Einsteller-Seite (eigene PIN), Kacheln: Sonn-/Feiertagsdienst (Raus/Rein), Müll, Abwesend, Notfall, Heizung (Shelly PM Mini Gen3).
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
- Einfach halten, nichts Überflüssiges. Keine +5/+10-Knöpfe, nur − und +. Leinenstroh-Abrechnung in Euro (Sack 10 €) gibt es.
- Haptisch, touchfreundlich, möglichst keine Datums-/Zeiteingabe per Tastatur.
- Warme Farben (Holz, Leder, Creme), kräftig und nicht fade.
- Kein „Zu tun“, kein „Zuletzt gebucht“ im Bestand, keine Reichweiten-Schätzung („reicht noch …“).
- Nur einmal bestätigen, keine doppelten Nachfragen.

## Offen
- Online-Erreichbarkeit für Einsteller: Cloudflare-Konto ist angelegt, eigene Domain fehlt noch.
  Plan: Cloudflare Tunnel (cloudflared in Termux) + Cloudflare Access (Login per Mail-Code).
  Den WLAN-Knopf von außen ausblenden.
