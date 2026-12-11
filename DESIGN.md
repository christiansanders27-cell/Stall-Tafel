# DESIGN.md – Dashboard-Basis (Stall-Tafel & eigene Projekte)

Verbindliche Regeln für alle Dashboards in diesem Projekt. Wer etwas baut oder ändert,
hält sich an diese Datei; Abweichungen nur mit Begründung im Code-Kommentar.

## 0. Ausgangslage

| | |
|---|---|
| Hauptgerät | Xiaomi Poco Pad M1, quer, 1280 × 800 CSS-px, Touch, Fully Kiosk |
| Nebengerät | Mac/Safari (nur Eintragen/Verwaltung, kein eigenes Layout nötig) |
| Zielgruppe | Einsteller (Laien, im Vorbeigehen, evtl. Handschuhe) und Inhaber (Verwaltung) |
| Datenquelle | eigener Python-Server im Stall-WLAN (`/api/data` als JSON), dazu Shelly-Messung, Open-Meteo |
| Technik-Grenze | muss in Safari iOS 12 laufen: **kein** `gap` bei Flexbox (Grid-`grid-gap` ist ok), **kein** `?.` und `??`, keine Build-Tools, alles in einer `index.html` |

## 1. Designrichtung: „Apple-klar, warm“

Aufgeräumt wie eine iPad-App, aber in warmen Stallfarben: hellbeiger Grund, cremeweiße Karten, große klare Schrift.
Farbe nur, wenn sie etwas bedeutet. Seit 06.12.2026 ersetzt diese Richtung den früheren Holz-Look.

- **Segment-Leiste** oben statt einzelner Reiter-Knöpfe (aktiver Teil weiß hervorgehoben).
- **Weiße Karten** mit großem Radius (20 px) und weichem, kaum sichtbarem Schatten – keine Rahmenlinien.
- **Eine Hauptaktion pro Ansicht** in Sattelbraun; Nebenaktionen als hellbraune Flächen mit dunkelbrauner Schrift.
- **Groß statt viel:** lieber weniger Elemente, die man aus 2 m Entfernung lesen kann.

### Farbpalette (CSS-Variablen im Block „APPLE-STIL“)

| Rolle | Variable | Wert | Einsatz |
|---|---|---|---|
| Hintergrund | `--bg` | `#f4ede3` | Seitenhintergrund |
| Surface | `--card` | `#fffdf9` | Karten, Kacheln, Fenster |
| Text | `--ink` | `#2b2118` | Text, Zahlen, Überschriften |
| Text leise | `--mut` | `#76665a` | Beschriftungen, Hinweise (5,4 : 1 auf Karte) |
| Linien | `--line` / `--line2` | `#ece2d4` / `#dccdb8` | Trennlinien / Eingabefelder |
| Füllung | `--fill` | `rgba(150,105,60,.12)` | Nebenknöpfe, Chips, Plus/Minus, PIN-Tasten (Schrift darauf `#8a4515`) |
| Akzent | `--blue` (Name historisch) | `#a8581f` Sattelbraun | Hauptaktion, ausgewählte Chips (weiß darauf 5,2 : 1) |
| Positiv | `--ok` / `--okbg` | `#4e7a36` / `#eef4e6` | erledigt, Bestätigung |
| Negativ / Warnung | `--warn` / `--warnbg` | `#c0321f` / `#fdeeea` | Ausfall, offen, nachbestellen, abwesend, „Wichtig“ |

Regel: Jede Warnfarbe hat **zusätzlich Text** („2 offen“, „Keine Verbindung!“) – Farbe nie allein.
Warnende Kacheln bekommen einen roten Punkt vor dem Titel und rote Statuszeile.

### Typografie

Schrift: **Inter** (sieht aus wie Apples SF), Ersatz `-apple-system`, Roboto.

| Stufe | Größe / Stärke | Beispiel |
|---|---|---|
| Uhr / Großwert | 64 px / 700, Laufweite −0,03 em | 15:25 |
| Seitentitel | 30 px / 700 | Admin |
| Kennzahl | 34–48 px / 700 | 3° · 18 Ballen |
| Inhalt für Einsteller | 21–24 px / 600 | Aushang, Name |
| Standardtext | 17–18 px / 400–500 | Listen |
| Label | 13 px / 600, Versalien, grau | WETTER AUETAL |
| Hinweis | 15 px / 400, `--mut` (nie kleiner) | Antippen zum Eintragen |

Zahlen immer mit Einheit („3 Ballen“, „47,8 W“, „3,5 kg“), deutsches Komma.

### Raster & Abstände

- Abstandsskala: **6 · 8 · 10 · 14 · 18 · 22 px**. Zwischen Karten immer 14 px.
- Hauptfläche: 22 px Innenabstand, Radius 18 px.
- Karten/Kacheln: Radius 20 px, kein Rahmen, Schatten `0 1px 2px rgba(0,0,0,.04), 0 6px 20px rgba(0,0,0,.06)`
  (kaum sichtbar – **kein** Glow). Tippen: kurz auf 98 % verkleinern.
- Touch-Ziele mindestens **56 × 56 px**; Hauptaktion mindestens 70 px hoch.
- Abstände zwischen Flex-Kindern über `margin` (wegen iOS 12), nicht über `gap`.

## 2. Informationshierarchie

Die Übersicht passt **ohne Scrollen** auf 1280 × 800.

1. **Oben – Jetzt-Zeile (kompakt):** Uhr + Datum · wichtigster Tagesstatus (z. B. Wintertaxi)
   · die eine Hauptaktion. Höchstens 3 Elemente.
2. **Mitte – Hauptinhalt (größte Fläche):** das, was alle lesen müssen (Schwarzes Brett),
   daneben Kontext (Wetter). Bei Daten-Dashboards: hier die Hauptvisualisierung (Trend/Chart).
3. **Unten – Status-Leiste:** gleich große Kacheln, je *Name + ein Satz Status*
   („2 offen“, „Hufschmied Fr 11.12.“). Antippen öffnet die Einzelheiten im Fenster.
4. **Details** (Tabellen, Filter, Bearbeiten) liegen in Reitern oder Fenstern, nie auf der Übersicht.

### Kennzahl-Karten (KPI)

Eine KPI-Karte hat immer: **Label · Wert mit Einheit · Zeitraum/Kontext**.
Veränderung nur, wenn es einen echten Vergleichswert gibt, und dann mit Bezug:
„+4 Ballen ggü. November“ – nie eine nackte Prozentzahl.
Höchstens 4 KPIs nebeneinander.

### Charts (falls nötig)

- Erst fragen: Reicht eine Zahl oder ein Satz? Dann kein Chart.
- Verlauf → Linie; Vergleich → Balken (Achse ab 0); Anteil → gestapelter Balken, kein Torten-3D.
- Beschriftung direkt an der Linie/am Balken statt Legende; max. 3 Reihen.
- Immer eine Text-/Tabellen-Alternative.

### Tabellen

- Zahlen rechtsbündig, Einheit im Spaltenkopf („Späne / Ballen“), `–` für 0.
- Summenzeile unten, fett. Zeilenhöhe ≥ 48 px.
- Aktionen pro Zeile sichtbar (kein Verstecken hinter „…“).

## 3. Anti-AI-Slop-Regeln

Verboten:

- Glow, Neon, Glassmorphism, Blur-Hintergründe, Schlagschatten > 6 px Unschärfe
- Farbverläufe (Apple-Stil arbeitet mit flachen Flächen)
- Bunte Kacheln „weil es lebendig wirkt“; Emoji/Icons als Deko auf jeder Kachel
- Platzhalter, die wie Daten aussehen: „frei · frei“, „0 %“, „−100 %“, „Lorem“, Fantasie-Trends
- Badges ohne Aussage („Neu“, „Pro“, Zähler, die nichts zählen)
- Animationen, die nicht Zustand anzeigen (erlaubt: kurzes Bestätigen, Laden)

Stattdessen: Wenn etwas fehlt, steht dort in Worten, **was fehlt und was man tun kann**.

## 4. Zustände (Pflicht für jede Karte/Ansicht)

| Zustand | Muster | Beispiel aus der Tafel |
|---|---|---|
| Laden | Satz in `--mut`, kein Spinner-Gewitter | „Wetter wird geladen …“ |
| Leer (Erstnutzung) | Überschrift + was zu tun ist + Knopf dorthin | „Noch keine Pferde angelegt“ → [Zur Verwaltung] |
| Leer (normal) | ruhiger Satz | „Keine Aushänge.“, „Alles erledigt – danke!“ |
| Nicht eingerichtet | Element ausblenden oder klar sagen | Heizungs-Kachel erscheint erst mit Shelly |
| Fehler Dienst | was ausfällt + Folge | „Kein Internet – Wetter gerade nicht verfügbar.“ |
| Offline (Server weg) | roter Balken oben **mit Stand-Uhrzeit** | „… Anzeige zeigt den Stand von 14:44 Uhr.“ |
| Warnung | `--warn`-Rand + Text, Kachel bleibt hell | Lager „1× nachbestellen“ |
| Beispieldaten | gestrichelter Hinweisbalken | „Beispieldaten – unter Verwaltung …“ |

## 5. Komponenten & Benennung

Klassen sind kurz und deutsch-nah; neue Komponenten bekommen einen Eintrag hier.

| Komponente | Klasse | Zweck |
|---|---|---|
| Karte | `.card` (+ `h4` als Label) | jede Inhaltsgruppe |
| Status-Kachel | `.htile` (+ `.warn`) | untere Leiste der Übersicht |
| Hauptaktion | `.ok` | sattelbraun, einmal pro Ansicht |
| Nebenaktion | `.sec` (+ `.danger`) | hellbraune Fläche, dunkelbraune Schrift |
| Abbrechen | `.no` | im Fenster |
| Fenster | `modal()` + `.mbox` / `.mbox.wide` | Details, Bestätigung |
| Plus/Minus | `.stp` + Wert `.kgv` | Mengen ohne Tippen |
| Mengenleiste | `qtyCtl(key, einheit)` | −/+, +5/+10/+20, ↺ |
| Auswahl-Chip | `.fchip` (+ `.on`) | Futter, Dauer, Pferd, Zeit |
| Aushang | `.board` / `.bn` (+ `.prio`) | Schwarzes Brett |
| Leerer Zustand | `.empty` | siehe Abschnitt 4 |
| Bestätigung | `confirmBox()` → `doneBox()` mit Rückgängig | jede Buchung |

Funktionsnamen: `renderXxx()` baut eine Ansicht, `xxxCard()` liefert HTML einer Karte,
`bindXxx()` hängt Ereignisse an, `xxxEditor()` ist ein Verwaltungsbereich.

## 6. Bedienung & Texte

- Eingaben **antippen statt tippen**: Zahlen über −/+ und Schnellknöpfe, Auswahl über Chips,
  Dauer über Knöpfe („1 Woche“) statt Datumsfeld. Tastatur nur für Namen und freie Texte.
- Jede Buchung: Bestätigungsfenster → Erfolgsmeldung mit **Rückgängig**.
- Du-Form, kurze Sätze, keine Fachbegriffe. Geräte richtig benennen („das Tablet“, nicht „Pi“/„PC“).
- PIN nur für Inhaber-Bereiche; alles, was Einsteller brauchen, geht ohne PIN.

## 7. Prüfen, bevor es raus geht

1. Auf 1280 × 800 gerendert ansehen – Übersicht ohne Scrollen?
2. Leer, Laden, Fehler, Offline einmal durchgespielt?
3. Jede Farbe hat einen Text dazu? Kontrast ≥ 4,5 : 1?
4. Kein Platzhalter, der wie echte Daten aussieht?
5. Syntax-Check (`node --check`) und iOS-12-Regeln eingehalten?
