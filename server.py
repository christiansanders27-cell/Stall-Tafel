#!/usr/bin/env python3
"""Stall-Tafel – kleiner Server für den Raspberry Pi.

Startet einen Webserver auf Port 8080. Alle Geräte im Heim-WLAN öffnen
http://stall-tafel.local:8080 und sehen dieselben Daten.
Daten:      ./data/data.json
Sicherung:  ./data/backups/ (automatisch einmal pro Tag, die letzten 90 Tage)
Nur Python 3, keine Zusatzpakete nötig.
"""
import json
import base64
import re
import hashlib
import socket
import sys, io, zipfile, subprocess, signal, tempfile
import math, os, shutil, threading, time, random, string, datetime, urllib.request, urllib.parse
from http.server import ThreadingHTTPServer, SimpleHTTPRequestHandler

PORT = int(os.environ.get("STALL_PORT", "8080"))
BASE = os.path.dirname(os.path.abspath(__file__))
WEB = os.path.join(BASE, "web")
DATA_DIR = os.path.join(BASE, "data")

# ---------- Update-Knopf: neue Version von GitHub holen ----------
UPD_REPO = "christiansanders27-cell/stall-tafel"
UPD_ZIP = os.environ.get("STALL_UPD_ZIP", "https://github.com/%s/archive/refs/heads/main.zip" % UPD_REPO)
UPD_VER = os.environ.get("STALL_UPD_VER", "https://raw.githubusercontent.com/%s/main/version.txt" % UPD_REPO)
PREV_DIR = os.path.join(os.path.dirname(BASE), "stall-tafel-vorher")
UPD = {"remote": "", "checked": 0}


def read_version(folder):
    try:
        with open(os.path.join(folder, "version.txt"), encoding="utf-8") as f:
            return f.read().strip()[:40]
    except Exception:
        return ""


VERSION = read_version(BASE)


def update_check():
    try:
        req = urllib.request.Request(UPD_VER + "?t=%d" % time.time(), headers={"User-Agent": "Stall-Tafel", "Cache-Control": "no-cache"})
        with urllib.request.urlopen(req, timeout=15) as r:
            UPD["remote"] = r.read().decode("utf-8", "ignore").strip()[:40]
        UPD["checked"] = int(time.time())
    except Exception:
        pass


def restart_soon():
    def go():
        try:
            os.execv(sys.executable, [sys.executable] + sys.argv)
        except Exception:
            os._exit(1)  # der Autostart-Loop startet die Tafel nach 5 Sekunden neu
    threading.Timer(1.5, go).start()


def update_run():
    req = urllib.request.Request(UPD_ZIP, headers={"User-Agent": "Stall-Tafel"})
    with urllib.request.urlopen(req, timeout=90) as r:
        blob = r.read()
    z = zipfile.ZipFile(io.BytesIO(blob))
    if z.testzip() is not None:
        raise ValueError("Download beschädigt – bitte nochmal versuchen")
    names = z.namelist()
    pre = names[0].split("/")[0] + "/"
    if pre + "server.py" not in names or pre + "web/index.html" not in names:
        raise ValueError("Download unvollständig – bitte nochmal versuchen")
    # 1. Neue Version in einen eigenen Ordner legen und dort probeweise starten
    neu = tempfile.mkdtemp(prefix="stall-tafel-neu-", dir=os.path.dirname(BASE))
    try:
        for n in names:
            rel = n[len(pre):]
            if not rel or n.endswith("/") or rel.startswith("data/") or rel == "log.txt":
                continue
            dst = os.path.normpath(os.path.join(neu, rel))
            if not dst.startswith(neu + os.sep):
                continue
            os.makedirs(os.path.dirname(dst), exist_ok=True)
            with open(dst, "wb") as f:
                f.write(z.read(n))
        test_start(neu)
        version = read_version(neu)
        # 2. aktuelle Version sichern (ohne Daten), dann erst austauschen
        shutil.rmtree(PREV_DIR, ignore_errors=True)
        shutil.copytree(BASE, PREV_DIR, ignore=shutil.ignore_patterns("data", ".git", "__pycache__", "log.txt"))
        try:
            shutil.copytree(neu, BASE, dirs_exist_ok=True, ignore=shutil.ignore_patterns("data", "__pycache__"))
        except Exception:
            shutil.copytree(PREV_DIR, BASE, dirs_exist_ok=True)  # Speicher voll o. ä.: alles zurück
            raise ValueError("Update konnte nicht gespeichert werden – alte Version bleibt")
    finally:
        shutil.rmtree(neu, ignore_errors=True)
    try:
        os.remove(UPD_FAIL)
    except OSError:
        pass
    # 3. Wächter aus der ALTEN Version: holt sie zurück, falls die neue nicht hochkommt
    subprocess.Popen([sys.executable, os.path.join(PREV_DIR, "server.py"), "--waechter", BASE, str(PORT), str(os.getpid()), version],
                     cwd=PREV_DIR, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, start_new_session=True)
    restart_soon()


def answers(port, version=None):
    """Antwortet eine Tafel auf diesem Port (und in der erwarteten Version)?"""
    try:
        op = urllib.request.build_opener(urllib.request.ProxyHandler({}))
        with op.open("http://127.0.0.1:%d/api/data" % port, timeout=5) as r:
            x = json.load(r)
        with op.open("http://127.0.0.1:%d/" % port, timeout=5) as r:
            page = r.read()
        return "people" in x and b"</html>" in page and (version is None or x.get("version") == version)
    except Exception:
        return False


def test_start(folder):
    """Startet die neue Version kurz mit einer Kopie der Daten auf einem freien Port."""
    os.makedirs(os.path.join(folder, "data"), exist_ok=True)
    x = load()
    x["notify"], x["heat"] = {}, {}  # im Probelauf keine Push-Nachrichten und keine Heizungsabfrage
    with open(os.path.join(folder, "data", "data.json"), "w", encoding="utf-8") as f:
        json.dump(x, f, ensure_ascii=False)
    with socket.socket() as so:
        so.bind(("127.0.0.1", 0))
        port = so.getsockname()[1]
    p = subprocess.Popen([sys.executable, os.path.join(folder, "server.py")], cwd=folder, env=dict(os.environ, STALL_PORT=str(port)),
                         stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    try:
        end = time.time() + 40
        while time.time() < end:
            if p.poll() is not None:
                break
            if answers(port, read_version(folder)):
                return
            time.sleep(0.5)
        raise ValueError("Neue Version startet nicht – die alte läuft unverändert weiter")
    finally:
        p.kill()
        p.wait()


def waechter(base, port, pid, version):
    """Läuft nach einem Update nebenher: Startet die neue Version nicht, kommt die alte zurück."""
    time.sleep(6)
    end, good = time.time() + 90, 0
    while time.time() < end:
        good = good + 1 if answers(port, version) else 0
        if good >= 5:
            return  # läuft stabil
        time.sleep(2)
    shutil.copytree(BASE, base, dirs_exist_ok=True, ignore=shutil.ignore_patterns("data", "__pycache__"))
    with open(os.path.join(base, "data", "update-fehler.txt"), "w", encoding="utf-8") as f:
        f.write(version)
    try:
        os.kill(pid, signal.SIGKILL)  # hängt sie nur, beenden; der Autostart startet die alte Version
    except OSError:
        pass


def update_rollback():
    if not os.path.isfile(os.path.join(PREV_DIR, "server.py")):
        raise ValueError("Keine vorherige Version vorhanden")
    shutil.copytree(PREV_DIR, BASE, dirs_exist_ok=True, ignore=shutil.ignore_patterns("data", "__pycache__"))
    restart_soon()
DATA = os.path.join(DATA_DIR, "data.json")
BACKUPS = os.path.join(DATA_DIR, "backups")
PHOTOS = os.path.join(DATA_DIR, "photos")
LOCK = threading.Lock()
UPD_FAIL = os.path.join(DATA_DIR, "update-fehler.txt")

# ---------- Rohrbegleitheizung (Shelly-Zwischenstecker mit Strommessung) ----------
HEAT = {"configured": False, "ok": False, "on": False, "w": 0.0, "relay": True, "since": None, "checked": None}


def bday(v):
    """Geburtstag als 'JJJJ-MM-TT'; Jahr unbekannt = '0000-MM-TT' (sonst leer)."""
    v = str(v or "")
    return v if re.match(r"^\d{4}-\d{2}-\d{2}$", v) else ""


def push(title, msg, prio="default", topic=None):
    """Schickt eine Nachricht an die kostenlose ntfy-App (Thema in der Verwaltung)."""
    if topic is None:
        with LOCK:
            topic = ((load().get("notify") or {}).get("topic") or "")
    topic = topic.strip()
    if not topic:
        return False
    try:
        body = json.dumps({"topic": topic, "title": title, "message": msg, "priority": {"default": 3, "high": 4, "urgent": 5}.get(prio, 3), "tags": ["horse"]}).encode("utf-8")
        req = urllib.request.Request("https://ntfy.sh/", data=body, headers={"Content-Type": "application/json"})
        urllib.request.urlopen(req, timeout=10).read()
        return True
    except Exception:
        return False


def heat_state_name():
    if not HEAT["configured"]:
        return "none"
    if not HEAT["ok"]:
        return "bad"
    if not HEAT["relay"]:
        return "relay"
    return "ok"


def heat_loop():
    """Fragt alle 30 s den Shelly ab: zieht die Heizung Strom, ist sie an. Meldet Ausfälle per Push."""
    fails, alerted = 0, False
    while True:
        try:
            with LOCK:
                cfg = load().get("heat") or {}
            ip, limit = (cfg.get("ip") or "").strip(), float(cfg.get("limit", 10))
            HEAT["configured"] = bool(ip)
            if ip:
                try:
                    st = None
                    # Zwischenstecker (Plug) = "Switch", Messmodul ohne Relais (PM Mini) = "PM1"
                    for comp in ("Switch", "PM1"):
                        try:
                            with urllib.request.urlopen(f"http://{ip}/rpc/{comp}.GetStatus?id=0", timeout=5) as r:
                                st = json.load(r)
                            if "apower" in st:
                                break
                        except Exception:
                            st = None
                    if st is None or "apower" not in st:
                        raise IOError("keine Antwort")
                    w = float(st.get("apower", 0)); relay = bool(st.get("output", True)); on = relay and w > limit
                    if on != HEAT["on"] or HEAT["since"] is None or not HEAT["ok"]:
                        HEAT["since"] = time.time() * 1000
                    HEAT.update(ok=True, on=on, w=round(w, 1), relay=relay)
                    fails = 0
                except Exception:
                    fails += 1
                    if HEAT["ok"]:
                        HEAT["since"] = time.time() * 1000
                    HEAT.update(ok=False, on=False, w=0.0)
                HEAT["checked"] = time.time() * 1000
                # Push: erst nach 2 Fehlversuchen (1 Minute), damit kurze WLAN-Aussetzer nicht nerven
                bad = (fails >= 2) or (HEAT["ok"] and not HEAT["relay"])
                if bad and not alerted:
                    alerted = push("⚠ Rohrbegleitheizung", "Die Heizung meldet sich nicht mehr – Sicherung/FI im Stall prüfen!" if not HEAT["ok"]
                                   else "Der Zwischenstecker ist ausgeschaltet – die Heizung bekommt keinen Strom!", "urgent") or True
                elif not bad and alerted and HEAT["ok"]:
                    push("✓ Rohrbegleitheizung", "Die Heizung ist wieder erreichbar.")
                    alerted = False
        except Exception:
            pass
        time.sleep(30)


# ---------- Wetter (Open-Meteo, kostenlos, ohne Anmeldung) ----------
WEATHER = {}
LAT, LON = 52.215, 9.237  # Auetal


def weather_loop():
    while True:
        try:
            url = ("https://api.open-meteo.com/v1/forecast?latitude=%s&longitude=%s&current=temperature_2m,weather_code,wind_speed_10m"
                   "&daily=temperature_2m_min,temperature_2m_max,precipitation_probability_max,weather_code,sunrise,sunset"
                   "&hourly=temperature_2m,precipitation_probability,precipitation,wind_gusts_10m,weather_code"
                   "&timezone=Europe%%2FBerlin&forecast_days=7") % (LAT, LON)
            with urllib.request.urlopen(url, timeout=15) as r:
                w = json.load(r)
            c, dd = w.get("current", {}), w.get("daily", {})
            WEATHER.clear()
            WEATHER.update(t=c.get("temperature_2m"), code=c.get("weather_code"), wind=c.get("wind_speed_10m"),
                           days=[{"d": dd["time"][i], "min": dd["temperature_2m_min"][i], "max": dd["temperature_2m_max"][i], "rain": dd["precipitation_probability_max"][i],
                                  "code": dd["weather_code"][i], "rise": (dd.get("sunrise") or [""] * 9)[i], "set": (dd.get("sunset") or [""] * 9)[i]}
                                 for i in range(len(dd.get("time", [])))], at=time.time() * 1000)
            # Stundenwerte für die Reitwetter-Ampel (ab der aktuellen Stunde, 18 Stunden)
            hh, nowh = w.get("hourly", {}), time.strftime("%Y-%m-%dT%H:00")
            hrs = []
            for i, ts in enumerate(hh.get("time", [])):
                if ts >= nowh and len(hrs) < 24:
                    g = lambda k: (hh.get(k) or [None] * 99)[i]
                    hrs.append({"h": ts, "t": g("temperature_2m"), "pp": g("precipitation_probability"), "pr": g("precipitation"),
                                "g": g("wind_gusts_10m"), "code": g("weather_code")})
            WEATHER["hours"] = hrs
        except Exception:
            if WEATHER.get("t") is None:
                WEATHER["failed"] = True  # Tafel zeigt dann „Kein Internet“ statt „wird geladen“
            time.sleep(300)  # bald nochmal versuchen
            continue
        time.sleep(1800)





NEWS = {}


def nds_holidays(y):
    """Gesetzliche Feiertage Niedersachsen (für den Sonn-/Feiertagsdienst)."""
    a, b, c = y % 19, y // 100, y % 100
    dd, e = b // 4, b % 4
    f = (b + 8) // 25
    g = (b - f + 1) // 3
    h = (19 * a + b - dd - g + 15) % 30
    i, k = c // 4, c % 4
    l = (32 + 2 * e + 2 * i - h - k) % 7
    m = (a + 11 * h + 22 * l) // 451
    mo = (h + l - 7 * m + 114) // 31
    da = (h + l - 7 * m + 114) % 31 + 1
    E = datetime.date(y, mo, da)
    t = datetime.timedelta
    return {datetime.date(y, 1, 1): "Neujahr", E - t(2): "Karfreitag", E + t(1): "Ostermontag", datetime.date(y, 5, 1): "Tag der Arbeit",
            E + t(39): "Christi Himmelfahrt", E + t(50): "Pfingstmontag", datetime.date(y, 10, 3): "Tag der Deutschen Einheit",
            datetime.date(y, 10, 31): "Reformationstag", datetime.date(y, 12, 25): "1. Weihnachtstag", datetime.date(y, 12, 26): "2. Weihnachtstag"}


def dienst_check():
    """3 Tage vor Sonn-/Feiertag: Push an den Stallbesitzer, wenn noch niemand rausbringt/reinholt."""
    if datetime.datetime.now().hour < 9:
        return
    day = datetime.date.today() + datetime.timedelta(days=3)
    hol = nds_holidays(day.year).get(day)
    if day.weekday() != 6 and not hol:
        return
    iso = day.isoformat()
    with LOCK:
        d = load()
        if d.get("dienstPush") == iso:
            return
        e = (d.get("dienst") or {}).get(iso) or {}
        miss = [n for k, n in (("m", "morgens rausbringen"), ("a", "abends reinholen")) if not e.get(k)]
        d["dienstPush"] = iso
        save(d)
        topic = (d.get("notify") or {}).get("topic", "")
    if miss:
        wd = hol or "Sonntag"
        push("🐴 Noch niemand für " + wd + " " + day.strftime("%d.%m."), "Offen: " + " und ".join(miss) + ". Eintragen auf der Tafel unter „Sonntagsdienst“.", topic=topic)
QOTD = {}
QOTD_FILE = os.path.join(DATA_DIR, "qotd.json")


def qotd_fetch():
    """Zitat des Tages von zitat-service.de – einmal pro Tag, kurze Zitate bevorzugt."""
    today = time.strftime("%Y-%m-%d")
    if QOTD.get("d") == today:
        return
    if not QOTD:
        try:
            with open(QOTD_FILE, encoding="utf-8") as f:
                QOTD.update(json.load(f))
            if QOTD.get("d") == today:
                return
        except Exception:
            pass
    best = None
    for _ in range(6):
        try:
            req = urllib.request.Request("https://api.zitat-service.de/v1/quote?language=de", headers={"User-Agent": "Stall-Tafel"})
            with urllib.request.urlopen(req, timeout=15) as r:
                js = json.load(r)
            q = (js.get("quote") or "").strip()
            if not q:
                continue
            a = (js.get("authorName") or "").strip()
            if a in ("Unbekannt", "unbekannt"):
                a = (js.get("source") or "").strip()
            cand = {"d": today, "q": q[:220], "a": a[:80]}
            if len(q) <= 140:
                best = cand
                break
            if not best or len(q) < len(best["q"]):
                best = cand
        except Exception:
            break
    if best:
        QOTD.clear()
        QOTD.update(best)
        try:
            os.makedirs(DATA_DIR, exist_ok=True)
            with open(QOTD_FILE, "w", encoding="utf-8") as f:
                json.dump(QOTD, f, ensure_ascii=False)
        except Exception:
            pass


def news_loop():
    """Nachrichten aus Deutschland (tagesschau-Schnittstelle, Ressort Inland), alle 30 Minuten."""
    import html as _html
    while True:
        try:
            dienst_check()
        except Exception:
            pass
        update_check()
        items = []
        try:
            req = urllib.request.Request("https://www.tagesschau.de/api2u/news/?ressort=inland", headers={"User-Agent": "Stall-Tafel"})
            with urllib.request.urlopen(req, timeout=15) as r:
                js = json.load(r)
            for n in js.get("news", []):
                ti = (n.get("title") or "").strip()
                if not ti:
                    continue
                txt = n.get("firstSentence") or ""
                if not txt:
                    for c in n.get("content") or []:
                        if c.get("type") == "text":
                            txt = re.sub(r"<[^>]+>", "", c.get("value") or "")
                            break
                items.append({"title": _html.unescape(ti)[:160], "text": _html.unescape(re.sub(r"<[^>]+>", "", txt)).strip()[:400],
                              "top": (n.get("topline") or "")[:60], "t": n.get("date", "")})
                if len(items) >= 12:
                    break
        except Exception:
            items = []
        if items:
            NEWS.clear()
            NEWS.update(items=items, at=time.time() * 1000)
            time.sleep(1800)
        else:
            time.sleep(600)


def norm_meals(ms):
    """Nur noch zwei Fütterungen: morgens (07:00) und abends (18:00)."""
    out = {}
    for m in ms or []:
        t = "07:00" if str(m.get("t", "07:00")) < "12:00" else "18:00"
        if t not in out:
            out[t] = dict(m, t=t)
    return [out[k] for k in sorted(out)]


def pin_hash(pid, pin):
    return hashlib.sha256(("stall-tafel:" + str(pid) + ":" + str(pin)).encode("utf-8")).hexdigest()


def check_mypin(d, a):
    """Eigene PIN eines Einstellers prüfen (für „Meine Seite“)."""
    h = (d.get("userPins") or {}).get(str(a.get("p", "")))
    if not h or h != pin_hash(a.get("p"), a.get("mypin", "")):
        raise PermissionError("PIN falsch")


TRIES, TRY_LOCK = {}, threading.Lock()


def guard(key, ok):
    """Schutz gegen PIN-Durchprobieren: nach 5 falschen Versuchen 1 Minute Pause, danach je 5 Minuten."""
    now = time.time()
    with TRY_LOCK:
        t = TRIES.get(key) or {"n": 0, "until": 0, "rounds": 0}
        if t["until"] > now:
            sec = int(t["until"] - now) + 1
            raise PermissionError("Zu viele falsche Versuche – bitte %s warten" % ("%d Sekunden" % sec if sec <= 60 else "%d Minuten" % math.ceil(sec / 60)))
        if ok:
            TRIES.pop(key, None)
            return
        t["n"] += 1
        if t["n"] >= 5:
            t.update(n=0, until=now + (60 if not t["rounds"] else 300), rounds=t["rounds"] + 1)
        if len(TRIES) > 500:
            TRIES.clear()
        TRIES[key] = t
    raise PermissionError("PIN falsch")


def who(d, ip, headers, req=None):
    """Wer fragt? "admin", die Kennung eines Einstellers oder None (nur öffentliche Daten)."""
    req = req or {}
    pin = str(req.get("pin") or headers.get("X-Pin") or "")
    if pin:
        guard((ip, "admin"), pin == str(d.get("pin")))
        return "admin"
    p, my = str(req.get("p") or ""), str(req.get("mypin") or "")
    if not my:
        p, my = str(headers.get("X-P") or ""), str(headers.get("X-My") or "")
    if my and find(d["people"], "id", p):
        h = (d.get("userPins") or {}).get(p)
        guard((ip, p), bool(h) and h == pin_hash(p, my))
        return p
    return None


def uid():
    return "".join(random.choice(string.ascii_lowercase + string.digits) for _ in range(8))


def sample():
    now = time.time() * 1000
    day = 86400000
    d = {
        "rev": 1, "pin": "1234", "sample": True,
        "people": [{"id": "p1", "name": "Anna", "horse": "Luna"}, {"id": "p2", "name": "Ben", "horse": "Ferro"},
                   {"id": "p3", "name": "Clara", "horse": "Sunny"}, {"id": "p4", "name": "David", "horse": "Max"},
                   {"id": "p5", "name": "Eva", "horse": "Bella"}, {"id": "p6", "name": "Finn", "horse": "Sammy"}],
        "products": [{"id": "ls", "name": "Leinenstroh", "unit": "Sack", "stock": 30, "min": 5, "price": 10.0}],
        "tasks": [],
        "log": [], "tlog": [],
    }
    d["feed"] = {
        "p1": {"meals": [{"t": "07:00", "heu": "3 kg", "kraft": "1 Schippe Müsli", "zus": "50 g Mineral"}, {"t": "18:00", "heu": "4 kg", "kraft": "½ Schippe Hafer", "zus": ""}], "note": "Heu vorher nass machen", "meds": []},
        "p2": {"meals": [{"t": "07:00", "heu": "4 kg", "kraft": "1 Schippe Hafer", "zus": ""}, {"t": "12:00", "heu": "2 kg", "kraft": "", "zus": ""}, {"t": "18:00", "heu": "4 kg", "kraft": "1 Schippe Müsli", "zus": "50 ml Leinöl"}], "note": "", "meds": [{"text": "Schmerzmittel: 1 Beutel morgens ins Futter", "until": (datetime.date.today() + datetime.timedelta(days=5)).isoformat()}]},
        "p3": {"meals": [{"t": "07:00", "heu": "3 kg", "kraft": "1 l Heucobs", "zus": ""}, {"t": "18:00", "heu": "3 kg", "kraft": "1 l Heucobs", "zus": "Kräuter"}], "note": "Heucobs 30 Minuten einweichen", "meds": []},
        "p4": {"meals": [{"t": "07:00", "heu": "5 kg", "kraft": "1 Schippe Pellets", "zus": ""}, {"t": "18:00", "heu": "5 kg", "kraft": "1 Schippe Pellets", "zus": ""}], "note": "Frisst langsam – in Ruhe lassen", "meds": []},
        "p5": {"meals": [{"t": "07:00", "heu": "3 kg", "kraft": "½ Schippe Müsli", "zus": "50 g Mineral"}, {"t": "18:00", "heu": "3 kg", "kraft": "", "zus": ""}], "note": "", "meds": []},
        "p6": {"meals": [{"t": "06:30", "heu": "4 kg", "kraft": "", "zus": ""}, {"t": "13:00", "heu": "2 kg", "kraft": "", "zus": ""}, {"t": "19:00", "heu": "4 kg", "kraft": "1 Schippe Hafer", "zus": ""}], "note": "", "meds": []},
    }
    today = datetime.date.today()
    iso = lambda n: (today + datetime.timedelta(days=n)).isoformat()
    d["notes"] = [{"id": "n1", "t": now, "text": "Samstag ab 9 Uhr kommt der Hufschmied – Pferde bitte drinlassen.", "until": iso(6), "prio": True},
                  {"id": "n2", "t": now - day, "text": "Koppel 3 ist wegen Nachsaat gesperrt.", "until": "", "prio": False}]
    d["events"] = [{"id": "e1", "p": "all", "type": "Hufschmied", "date": iso(5), "note": "ab 9 Uhr"},
                   {"id": "e2", "p": "p5", "type": "Impfung", "date": iso(3), "note": "Influenza/Tetanus"},
                   {"id": "e3", "p": "p2", "type": "Tierarzt", "date": iso(1), "note": "Kontrolle Lahmheit"},
                   {"id": "e4", "p": "all", "type": "Wurmkur", "date": iso(12), "note": "Kotprobe vorher abgeben"}]
    d["pastures"] = ["Koppel 1", "Koppel 2", "Koppel 3", "Paddock"]
    d["graze"] = {"p1": {"where": "Koppel 1", "out": "08:00", "in": "16:30"}, "p2": {"where": "Paddock", "out": "08:00", "in": "16:30"},
                  "p3": {"where": "Koppel 1", "out": "08:00", "in": "16:30"}, "p4": {"where": "Koppel 2", "out": "09:00", "in": "17:00"},
                  "p5": {"where": "Koppel 2", "out": "09:00", "in": "17:00"}, "p6": {"where": "Paddock", "out": "08:00", "in": "16:30"}}
    d["away"] = [{"id": "a1", "p": "p1", "from": iso(1), "to": iso(4)}]
    d["shifts"] = ["Morgens", "Abends"]
    ids = ["p1", "p2", "p3", "p4", "p5", "p6"]
    d["rota"] = {str(wd): {"Morgens": ids[wd % 6], "Abends": ids[(wd + 3) % 6]} for wd in range(7)}
    for i, (p, pr, q) in enumerate([("p1", "ls", 2), ("p2", "ls", 1), ("p3", "ls", 2), ("p4", "ls", 1), ("p5", "ls", 2), ("p6", "ls", 1)]):
        d["log"].append({"id": uid(), "t": now - i * day, "p": p, "pr": pr, "q": q})
    return d


def load():
    if not os.path.exists(DATA):
        os.makedirs(BACKUPS, exist_ok=True)
        save(sample())
    with open(DATA, encoding="utf-8") as f:
        return json.load(f)


def save(d):
    os.makedirs(BACKUPS, exist_ok=True)
    tmp = DATA + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(d, f, ensure_ascii=False)
    os.replace(tmp, DATA)  # atomar: nie eine halb geschriebene Datei
    today = os.path.join(BACKUPS, "stall-tafel-" + datetime.date.today().isoformat() + ".json")
    if not os.path.exists(today):
        shutil.copy(DATA, today)
        old = sorted(os.listdir(BACKUPS))[:-90]
        for name in old:
            os.remove(os.path.join(BACKUPS, name))


def lan_ip():
    """Adresse der Tafel im Stall-WLAN (für den QR-Code „Aufs Handy“)."""
    try:
        so = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        so.connect(("10.255.255.255", 1))  # sendet nichts, ermittelt nur die eigene Adresse
        ip = so.getsockname()[0]
        so.close()
        return "" if ip.startswith("127.") else ip
    except Exception:
        return ""


def public(d, me=None):
    x = dict(d)
    # Buchungen und Zahlungen: Admin sieht alles, ein Einsteller nur seine eigenen, sonst niemand
    if me != "admin":
        x["log"] = [e for e in d.get("log", []) if me and e.get("p") == me]
        x["payments"] = [e for e in d.get("payments", []) if me and e.get("p") == me]
        x["limited"] = True
    x["pinLen"] = len(str(d.get("pin", "1234")))
    x["weather"] = dict(WEATHER)
    x["news"] = NEWS.get("items", [])
    x["version"] = VERSION
    x["updRemote"] = UPD.get("remote", "")
    x["updAvail"] = bool(UPD.get("remote")) and UPD.get("remote") != VERSION
    x["prevVersion"] = read_version(PREV_DIR) if os.path.isfile(os.path.join(PREV_DIR, "server.py")) else ""
    x["qotd"] = dict(QOTD) if QOTD.get("d") == time.strftime("%Y-%m-%d") else {}
    ip = lan_ip()
    x["lanUrl"] = f"http://{ip}:{PORT}/" if ip else ""
    x.pop("pin", None)
    x["pinSet"] = list((d.get("userPins") or {}).keys())
    x.pop("userPins", None)
    # Wunschbox ist geheim: nur Anzahl ungelesener Wünsche, Inhalte nur über die Admin-Abfrage
    x["wishNew"] = len([w for w in d.get("wishes", []) if not w.get("read")])
    x.pop("wishes", None)
    x["heatState"] = dict(HEAT)
    hc = d.get("heat") or {}
    if hc.get("demo") and not (hc.get("ip") or "").strip():
        # Vorführ-Anzeige: tut so, als ob die Heizung läuft (aus, sobald ein Zwischenstecker eingetragen ist)
        now = time.time() * 1000
        x["heatState"] = {"configured": True, "ok": True, "on": True, "relay": True,
                          "w": round(47.5 + 1.5 * math.sin(now / 600000.0), 1),
                          "since": hc.get("demoSince") or now, "checked": now - (now % 30000)}
    # Kennung für alles, was sich ohne Buchung ändert – die Anzeige zeichnet sich dann neu
    hs = x["heatState"]
    x["live"] = hashlib.md5(json.dumps([WEATHER.get("at"), WEATHER.get("failed"), x["news"], x["updAvail"], hs.get("configured"), hs.get("ok"),
                                        hs.get("on"), hs.get("relay"), round((hs.get("w") or 0) / 20)], ensure_ascii=False).encode("utf-8")).hexdigest()[:12]
    try:
        with open(UPD_FAIL, encoding="utf-8") as f:
            x["updFail"] = f.read().strip()[:40]
    except OSError:
        pass
    return x


def find(lst, key, val):
    return next((x for x in lst if x.get(key) == val), None)


ADMIN_OPS = {"update-check", "update-run", "update-rollback", "poll-del", "wish-list", "wish-read", "wish-del", "book-month", "pay-add", "pay-del", "paid", "waste-ics", "waste-clear", "wifi", "emerg-info", "collect-add", "collect-del", "photo-del", "saver", "me-resetpin", "taxi", "hay-move", "hay-undo", "feed-opts", "night", "note-add", "note-del", "events", "graze", "pastures", "away-del", "notify", "push-test", "feed", "rota", "heat", "people", "product-set", "delivery", "delivery-undo", "storno", "pin", "reset", "import", "login"}


def apply(d, op, a):
    """Führt eine Änderung aus. Gibt Zusatzinfos zurück (z. B. neue IDs)."""
    now = time.time() * 1000
    if op in ADMIN_OPS and str(a.get("pin", "")) != str(d.get("pin")):
        raise PermissionError("PIN falsch")
    if op == "login":
        return {}
    if op == "taxi":
        rota = {}
        for k, v in (a.get("rota") or {}).items():
            if str(k) in "0123456" and len(str(k)) == 1:
                rota[str(k)] = {"out": str((v or {}).get("out", ""))[:20], "in": str((v or {}).get("in", ""))[:20]}
        t = d.get("taxi") or {}
        d["taxi"] = {"on": bool(a.get("on", True)), "rota": rota, "swap": t.get("swap", {})}
        return {}
    if op == "taxi-day":
        # Einsteller übernehmen/tauschen einen Tag (ohne PIN); leer = wieder wie Wochenplan
        day, slot, pid = str(a.get("date", ""))[:10], a.get("slot"), str(a.get("p", ""))[:20]
        if len(day) == 10 and slot in ("out", "in"):
            t = d.setdefault("taxi", {"on": True, "rota": {}, "swap": {}})
            sw = t.setdefault("swap", {})
            today = datetime.date.today().isoformat()
            for k in [k for k in sw if k < today]:
                del sw[k]  # alte Tage aufräumen
            sw.setdefault(day, {})[slot] = pid
        return {}
    if op == "book":
        check_mypin(d, a)  # nur mit eigener Einsteller-PIN – sonst könnte jeder für jeden buchen
        ids = []
        for it in a.get("items", []):
            pr, q = find(d["products"], "id", it.get("pr")), int(it.get("q", 0))
            if not pr or q <= 0 or not find(d["people"], "id", a.get("p")):
                continue
            e = {"id": uid(), "t": now, "p": a["p"], "pr": pr["id"], "q": q}
            d["log"].append(e)
            pr["stock"] -= q
            ids.append(e["id"])
        return {"ids": ids}
    if op in ("undo", "storno"):
        for i in list(a.get("ids", [a.get("id")])):
            e = find(d["log"], "id", i)
            if e:
                pr = find(d["products"], "id", e["pr"])
                if pr:
                    pr["stock"] += e["q"]
                d["log"].remove(e)
        return {}
    if op == "people":
        d["people"] = [{"id": p.get("id") or uid(), "name": str(p["name"])[:40], "horse": str(p.get("horse", ""))[:40]} for p in a["people"] if p.get("name")]
        return {}
    if op == "product-set":
        pr = find(d["products"], "id", a.get("id"))
        if pr and "min" in a:
            pr["min"] = max(0, int(a["min"]))
        if pr and "price" in a:
            pr["price"] = round(max(0.0, min(999.0, float(a["price"]))), 2)
        return {}
    if op == "hay-move":
        # Heu/Heulage: Eingang (+) und Ausgang (-) in Ballen, nur Inhaber
        k, q = str(a.get("k", "")), int(a.get("q", 0))
        if k in ("heu", "hl") and q != 0 and abs(q) <= 500:
            d.setdefault("hay", []).append({"id": uid(), "k": k, "q": q, "t": time.time() * 1000, "os": bool(a.get("os")) and q < 0})
        return {}
    if op == "os-book":
        # Offenstall: 1 Ballen Heu reingefahren – ohne PIN
        k = a.get("k") if a.get("k") in ("heu", "hl") else "heu"
        dest = "st" if a.get("dest") == "st" else "os"
        if dest == "os" and k != "heu":
            return {}
        d.setdefault("hay", []).append({"id": uid(), "k": k, "q": -1, "t": time.time() * 1000, dest: True})
        return {}
    if op == "os-undo":
        d["hay"] = [e for e in d.get("hay", []) if not (e.get("id") == a.get("id") and (e.get("os") or e.get("st")))]
        return {}
    if op == "hay-undo":
        d["hay"] = [e for e in d.get("hay", []) if e.get("id") != a.get("id")]
        return {}
    if op == "feed-opts":
        clean = lambda xs, n: [str(x).strip()[:40] for x in xs if str(x).strip()][:n]
        d["feedOpts"] = {"kraft": clean(a.get("kraft", []), 16), "zus": clean(a.get("zus", []), 16)}
        d["feedTimes"] = sorted(set(str(t)[:5] for t in a.get("times", []) if len(str(t)) == 5))[:6]
        return {}
    if op == "delivery":
        # Lieferung Einstreu: Bestand erhöhen und merken (für Rückgängig)
        pr, q = find(d["products"], "id", a.get("id")), int(a.get("q", 0))
        if pr and 0 < q <= 999:
            pr["stock"] += q
            d.setdefault("deliv", []).append({"id": uid(), "t": now, "pr": pr["id"], "q": q})
        return {}
    if op == "delivery-undo":
        e = find(d.get("deliv", []), "id", a.get("id"))
        if e:
            pr = find(d["products"], "id", e["pr"])
            if pr:
                pr["stock"] -= e["q"]
            d["deliv"].remove(e)
        return {}
    if op == "note-add":
        txt = str(a.get("text", "")).strip()[:200]
        if txt:
            by = str(a.get("by", "")).strip()[:40]
            if by:
                d["noteBy"] = by
            d.setdefault("notes", []).insert(0, {"id": uid(), "t": now, "text": txt, "until": str(a.get("until", ""))[:10], "prio": bool(a.get("prio")), "by": by})
        return {}
    if op == "note-del":
        d["notes"] = [n for n in d.get("notes", []) if n["id"] != a.get("id")]
        return {}
    if op == "events":
        d["events"] = sorted([{"id": e.get("id") or uid(), "p": str(e.get("p", "all")), "type": str(e.get("type", ""))[:30], "date": str(e.get("date", ""))[:10],
                               "note": str(e.get("note", ""))[:100], "own": bool(e.get("own"))} for e in a.get("events", []) if e.get("date")], key=lambda e: e["date"])[:200]
        return {}
    if op == "pastures":
        d["pastures"] = [str(x)[:30] for x in a.get("pastures", []) if str(x).strip()][:12]
        return {}
    if op == "graze":
        d["graze"] = {str(k): {"where": str(v.get("where", ""))[:30], "out": str(v.get("out", ""))[:5], "in": str(v.get("in", ""))[:5]}
                      for k, v in (a.get("graze") or {}).items() if find(d["people"], "id", k)}
        return {}
    if op == "away-add":
        if find(d["people"], "id", a.get("p")) and a.get("from") and a.get("to") and str(a["to"]) >= str(a["from"]):
            e = {"id": uid(), "p": a["p"], "from": str(a["from"])[:10], "to": str(a["to"])[:10]}
            d.setdefault("away", []).append(e)
            return {"id": e["id"]}
        return {}
    if op in ("away-del", "away-undo"):
        d["away"] = [e for e in d.get("away", []) if e["id"] != a.get("id")]
        return {}
    if op == "notify":
        d["notify"] = {"topic": str(a.get("topic", "")).strip()[:64], "group": str(a.get("group", (d.get("notify") or {}).get("group", ""))).strip()[:64]}
        return {}
    if op == "push-test":
        return {"pushed": push("Stall-Tafel", "Test: Push-Nachrichten funktionieren ✓", topic=(d.get("notify") or {}).get("topic", ""))}
    if op == "event-own":
        # Einsteller tragen Termine für ihr Pferd selbst ein (ohne PIN)
        if not find(d["people"], "id", a.get("p")) or len(str(a.get("date", ""))) != 10:
            return {}
        e = {"id": uid(), "p": a["p"], "type": str(a.get("type", ""))[:30], "date": str(a["date"])[:10], "note": "", "own": True}
        d["events"] = sorted(d.get("events", []) + [e], key=lambda x: x["date"])[:200]
        return {"id": e["id"]}
    if op == "event-own-del":
        d["events"] = [e for e in d.get("events", []) if not (e.get("id") == a.get("id") and e.get("own"))]
        return {}
    if op == "feed":
        if not find(d["people"], "id", a.get("p")):
            return {}
        meals = [{"t": str(m.get("t", ""))[:5], "heu": str(m.get("heu", ""))[:60], "kraft": str(m.get("kraft", ""))[:60], "zus": str(m.get("zus", ""))[:80]}
                 for m in a.get("meals", []) if m.get("t") or m.get("heu") or m.get("kraft") or m.get("zus")][:6]
        meds = [{"text": str(m.get("text", ""))[:100], "until": str(m.get("until", ""))[:10]} for m in a.get("meds", []) if m.get("text")][:5]
        d.setdefault("feed", {})[a["p"]] = {"meals": norm_meals(meals), "note": str(a.get("note", ""))[:300], "meds": meds}
        return {}
    if op == "feed-own":
        # Einsteller ohne PIN: Futter, Medikamente und Notiz ändern – Fütterungszeiten bleiben wie vom Inhaber festgelegt
        if not find(d["people"], "id", a.get("p")):
            return {}
        # Einsteller wählen selbst morgens/abends (es gibt keinen Futterplan im Admin mehr)
        meals = [{"t": m["t"], "heu": str(m.get("heu", ""))[:60], "kraft": str(m.get("kraft", ""))[:60], "zus": str(m.get("zus", ""))[:80]}
                 for m in norm_meals(a.get("meals", []))]
        meds = [{"text": str(m.get("text", ""))[:100], "until": str(m.get("until", ""))[:10]} for m in a.get("meds", []) if m.get("text")][:5]
        d.setdefault("feed", {})[a["p"]] = {"meals": meals, "note": str(a.get("note", ""))[:300], "meds": meds}
        if isinstance(a.get("info"), dict):
            i = a["info"]
            d.setdefault("info", {})[a["p"]] = {"health": str(i.get("health", ""))[:300], "vet": str(i.get("vet", ""))[:100], "smith": str(i.get("smith", ""))[:100],
                                               "tel": str(i.get("tel", ""))[:40], "emergency": str(i.get("emergency", ""))[:100],
                                               "hb": bday(i.get("hb")), "pb": bday(i.get("pb"))}
        return {}
    if op == "update-check":
        update_check()
        return {}
    if op == "update-run":
        update_run()
        return {"restarting": True}
    if op == "update-rollback":
        update_rollback()
        return {"restarting": True}
    if op == "poll-add":
        # Abstimmung: jeder Einsteller darf eine starten
        q = str(a.get("q", "")).strip()[:140]
        opts = [str(o).strip()[:60] for o in (a.get("opts") or []) if str(o).strip()][:6]
        if q and len(opts) >= 2:
            days = max(1, min(60, int(a.get("days", 7))))
            until = (datetime.date.today() + datetime.timedelta(days=days - 1)).isoformat()
            d.setdefault("polls", []).append({"id": uid(), "t": now, "q": q, "opts": opts, "by": str(a.get("by", ""))[:40], "until": until, "votes": {}})
        else:
            raise ValueError("Frage und mindestens 2 Antworten eintragen")
        return {}
    if op == "poll-vote":
        pl = find(d.get("polls", []), "id", a.get("id"))
        if pl and find(d["people"], "id", a.get("p")) and pl.get("until", "") >= datetime.date.today().isoformat():
            o = int(a.get("opt", -1))
            if 0 <= o < len(pl["opts"]):
                pl["votes"][a["p"]] = o
            else:
                pl["votes"].pop(a["p"], None)
        return {}
    if op == "poll-del":
        d["polls"] = [x for x in d.get("polls", []) if x.get("id") != a.get("id")]
        return {}
    if op == "dienst-set":
        # Sonn-/Feiertagsdienst: s = "m" (morgens raus) oder "a" (abends rein); p leer = austragen
        day, slot, p = str(a.get("d", "")), a.get("s"), a.get("p") or ""
        if not re.match(r"^\d{4}-\d{2}-\d{2}$", day) or slot not in ("m", "a"):
            raise ValueError("Ungültiger Tag")
        if p and not any(x["id"] == p for x in d.get("people", [])):
            raise ValueError("Name nicht gefunden")
        ds = d.setdefault("dienst", {})
        e = ds.setdefault(day, {})
        if p:
            e[slot] = p
        else:
            e.pop(slot, None)
        if not e:
            ds.pop(day, None)
        # alte Tage bleiben erhalten – für die Gerechtigkeits-Übersicht „seit Beginn“
        return {}
    if op == "wish-add":
        # Wunschbox: anonym – kein Name, nur das Datum (ohne Uhrzeit)
        txt = str(a.get("text", "")).strip()[:500]
        if txt:
            day = time.strftime("%Y-%m-%d")
            d.setdefault("wishes", []).append({"id": uid(), "d": day, "text": txt, "read": False})
            topic = (d.get("notify") or {}).get("topic", "")
            threading.Thread(target=push, args=("💌 Neuer Wunsch in der Wunschbox", "Im Admin unter Leute → Wunschbox lesen."), kwargs={"topic": topic}, daemon=True).start()
        return {}
    if op == "wish-list":
        return {"wishes": sorted(d.get("wishes", []), key=lambda w: (w.get("read"), w.get("d", "")), reverse=False)}
    if op == "wish-read":
        w = find(d.get("wishes", []), "id", a.get("id"))
        if w:
            w["read"] = not w.get("read")
        return {}
    if op == "wish-del":
        d["wishes"] = [x for x in d.get("wishes", []) if x.get("id") != a.get("id")]
        return {}
    if op == "emerg-info":
        d["emerg"] = {"addr": str(a.get("addr", "")).strip()[:200], "hint": str(a.get("hint", "")).strip()[:200]}
        return {}
    if op == "collect-add":
        if len(str(a.get("date", ""))) == 10:
            d.setdefault("collect", []).append({"id": uid(), "type": str(a.get("type", ""))[:30], "date": str(a["date"])[:10], "note": str(a.get("note", ""))[:100], "ps": []})
            d["collect"].sort(key=lambda c: c["date"])
        return {}
    if op == "collect-del":
        d["collect"] = [c for c in d.get("collect", []) if c.get("id") != a.get("id")]
        return {}
    if op == "collect-toggle":
        # Einsteller melden ihr Pferd zum Sammeltermin an/ab (ohne PIN)
        c = find(d.get("collect", []), "id", a.get("id"))
        pid = str(a.get("p", ""))
        if c and find(d["people"], "id", pid):
            if pid in c["ps"]:
                c["ps"].remove(pid)
            else:
                c["ps"].append(pid)
        return {}
    if op == "photo-del":
        pid = str(a.get("id", ""))
        d["photos"] = [x for x in d.get("photos", []) if x.get("id") != pid]
        if re.match(r"^[a-z0-9]{8}$", pid):
            try:
                os.remove(os.path.join(PHOTOS, pid + ".jpg"))
            except OSError:
                pass
        return {}
    if op == "book-month":
        # Einstreu für einen vergangenen Monat nachtragen (Monatssumme, wird vom Bestand abgezogen)
        pr, q, m = (d.get("products") or [None])[0], int(a.get("q", 0)), str(a.get("ym", ""))
        if pr and find(d["people"], "id", a.get("p")) and 0 < q <= 999 and re.match(r"^20\d\d-\d\d$", m):
            y, mo = int(m[:4]), int(m[5:])
            today = datetime.date.today()
            day = datetime.date(y, mo, 15)
            if (y, mo) == (today.year, today.month):
                day = today
            if day > today:
                raise ValueError("Monat liegt in der Zukunft")
            ts = time.mktime(datetime.datetime(day.year, day.month, day.day, 12).timetuple()) * 1000
            d["log"].append({"id": uid(), "t": ts, "p": a["p"], "pr": pr["id"], "q": q, "nach": True})
            pr["stock"] -= q
        return {}
    if op == "pay-add":
        # Zahlung eines Einstellers in Euro (Teilzahlung möglich)
        amt = round(float(a.get("amt", 0)), 2)
        if find(d["people"], "id", a.get("p")) and 0 < amt <= 100000:
            d.setdefault("payments", []).append({"id": uid(), "t": now, "p": a["p"], "amt": amt})
        return {}
    if op == "pay-del":
        d["payments"] = [x for x in d.get("payments", []) if x.get("id") != a.get("id")]
        return {}
    if op == "paid":
        # Einstreu-Entnahmen als bezahlt / offen markieren
        ids, val = set(a.get("ids") or []), bool(a.get("paid"))
        for e in d["log"]:
            if e.get("id") in ids:
                e["paid"] = val
        return {}
    if op == "waste-ics":
        # Abfuhrkalender (iCal-Datei der aws Schaumburg) einlesen: Restmüll, Papier, Gelbe Tonne
        txt = str(a.get("ics", ""))[:2_000_000].replace("\r\n ", "").replace("\n ", "")
        out = []
        for ev in txt.split("BEGIN:VEVENT")[1:]:
            ds, su = "", ""
            for line in ev.splitlines():
                if line.startswith("DTSTART"):
                    ds = line.split(":", 1)[-1].strip()[:8]
                elif line.startswith("SUMMARY"):
                    su = line.split(":", 1)[-1].strip().replace("\\,", ",")
            low = su.lower()
            k = "rest" if ("rest" in low or "hausm" in low) else "papier" if ("papier" in low or "pappe" in low or "ppk" in low) else "gelb" if ("gelb" in low or "wertstoff" in low or "lvp" in low or "verpack" in low) else ""
            if k and len(ds) == 8 and ds.isdigit():
                out.append({"d": ds[:4] + "-" + ds[4:6] + "-" + ds[6:], "k": k, "t": su[:60]})
        if not out:
            raise ValueError("Keine Termine für Restmüll, Papier oder Gelbe Tonne in der Datei gefunden")
        seen, clean = set(), []
        for x in sorted(out, key=lambda x: x["d"]):
            if (x["d"], x["k"]) not in seen:
                seen.add((x["d"], x["k"]))
                clean.append(x)
        d["waste"] = clean
        return {"n": len(clean)}
    if op == "waste-clear":
        d["waste"] = []
        return {}
    if op == "wifi":
        d["wifi"] = {"ssid": str(a.get("ssid", "")).strip()[:32], "pw": str(a.get("pw", ""))[:63]}
        return {}
    if op == "night":
        hm = lambda v, df: v if re.match(r"^([01]\d|2[0-3]):[0-5]\d$", str(v or "")) else df
        d["night"] = {"on": bool(a.get("on", True)), "from": hm(a.get("from"), "22:00"), "to": hm(a.get("to"), "06:00")}
        return {}
    if op == "saver":
        d["saver"] = {"on": bool(a.get("on", True)), "wait": max(1, min(30, int(a.get("wait", 3)))), "every": max(5, min(60, int(a.get("every", 10))))}
        return {}
    if op == "me-setpin":
        pid, np = str(a.get("p", "")), str(a.get("newpin", ""))
        if find(d["people"], "id", pid) and pid not in (d.get("userPins") or {}) and len(np) == 4 and np.isdigit():
            d.setdefault("userPins", {})[pid] = pin_hash(pid, np)
        return {}
    if op == "me-login":
        check_mypin(d, a)
        return {}
    if op == "me-resetpin":
        (d.get("userPins") or {}).pop(str(a.get("p", "")), None)
        return {}
    if op == "away-own-del":
        check_mypin(d, a)
        d["away"] = [x for x in d.get("away", []) if not (x.get("id") == a.get("id") and x.get("p") == a.get("p"))]
        return {}
    if op == "contact-add":
        name, tel = str(a.get("name", "")).strip()[:60], str(a.get("tel", "")).strip()[:30]
        if name or tel:
            d.setdefault("contacts", []).append({"id": uid(), "role": str(a.get("role", ""))[:30], "name": name, "tel": tel})
        return {}
    if op == "contact-del":
        d["contacts"] = [c for c in d.get("contacts", []) if c.get("id") != a.get("id")]
        return {}
    if op == "rota":
        d["shifts"] = [str(x)[:20] for x in a.get("shifts", []) if str(x).strip()][:4]
        d["rota"] = {str(k): {str(sk): str(sv) for sk, sv in (v or {}).items()} for k, v in (a.get("rota") or {}).items() if str(k) in "0123456"}
        return {}
    if op == "heat":
        old = d.get("heat") or {}
        demo = bool(a.get("demo"))
        d["heat"] = {"ip": str(a.get("ip", "")).strip()[:60], "limit": max(0.0, float(a.get("limit", 10) or 10)), "demo": demo,
                     "demoSince": (old.get("demoSince") if old.get("demo") else None) or time.time() * 1000 if demo else None}
        return {}
    if op == "pin":
        if str(a.get("new", "")).isdigit() and 4 <= len(str(a["new"])) <= 6:
            d["pin"] = str(a["new"])
        return {}
    if op == "reset":
        d.update({"sample": False, "people": [], "log": [], "tlog": []})
        for pr in d["products"]:
            pr["stock"] = 0
        return {}
    if op == "import":
        x = a.get("data") or {}
        if isinstance(x, dict) and x.get("limited"):
            raise ValueError("Diese Sicherung ist unvollständig")
        if isinstance(x, dict) and all(k in x for k in ("people", "products", "log")):
            # alles aus der Sicherung übernehmen (Heu, Brett, Futter, Termine …);
            # PINs und Live-Werte (Wetter, Heizung) bleiben wie auf dem Tablet
            skip = {"pin", "userPins", "rev", "weather", "news", "lanUrl", "qotd", "version", "updRemote", "updAvail", "prevVersion", "heatState", "pinLen", "pinSet", "live", "limited", "updFail", "authBad", "wishNew"}
            for k, v in x.items():
                if k not in skip:
                    d[k] = v
            d["sample"] = False
        return {}
    raise ValueError("Unbekannte Aktion")


class Handler(SimpleHTTPRequestHandler):
    def end_headers(self):
        # Seite nie zwischenspeichern, damit Updates sofort auf Tafel und Mac ankommen
        if not self.path.startswith("/api/"):
            self.send_header("Cache-Control", "no-cache")
        super().end_headers()

    def __init__(self, *args, **kw):
        super().__init__(*args, directory=WEB, **kw)

    def log_message(self, fmt, *args):
        pass  # ruhig bleiben

    def send_json(self, code, obj):
        body = json.dumps(obj, ensure_ascii=False).encode("utf-8")
        self.send_response(code)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Cache-Control", "no-store")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self):
        if self.path.startswith("/photos/"):
            m = re.match(r"^/photos/([a-z0-9]{8})\.jpg", self.path)
            f = os.path.join(PHOTOS, m.group(1) + ".jpg") if m else ""
            if not f or not os.path.exists(f):
                return self.send_json(404, {"error": "nicht gefunden"})
            with open(f, "rb") as fh:
                body = fh.read()
            self.send_response(200)
            self.send_header("Content-Type", "image/jpeg")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)
            return
        if self.path.startswith("/api/data"):
            with LOCK:
                d = load()
                try:
                    return self.send_json(200, public(d, who(d, self.client_address[0], self.headers)))
                except PermissionError:  # PIN inzwischen geändert: nur öffentliche Daten, Anzeige meldet ab
                    return self.send_json(200, dict(public(d), authBad=True))
        return super().do_GET()

    def do_POST(self):
        if self.path.startswith("/api/photo"):
            # Foto hochladen (nur Admin): JPEG, im Browser schon verkleinert
            try:
                n = int(self.headers.get("Content-Length", "0"))
                if n > 4_000_000:
                    return self.send_json(413, {"error": "Bild zu groß"})
                req = json.loads(self.rfile.read(n) or b"{}")
                raw = base64.b64decode(str(req.get("data", "")).split(",")[-1])
                if raw[:2] != b"\xff\xd8":
                    return self.send_json(400, {"error": "kein JPEG"})
                with LOCK:
                    d = load()
                    if who(d, self.client_address[0], self.headers, req) != "admin":
                        raise PermissionError("PIN falsch")
                    os.makedirs(PHOTOS, exist_ok=True)
                    pid = uid()
                    with open(os.path.join(PHOTOS, pid + ".jpg"), "wb") as fh:
                        fh.write(raw)
                    d.setdefault("photos", []).append({"id": pid, "t": time.time() * 1000})
                    d["rev"] = d.get("rev", 0) + 1
                    save(d)
                    return self.send_json(200, {"ok": True, "data": public(d, "admin")})
            except PermissionError as e:
                return self.send_json(403, {"error": str(e)})
            except Exception as e:  # noqa
                return self.send_json(400, {"error": str(e)})
        if not self.path.startswith("/api/op"):
            return self.send_json(404, {"error": "unbekannt"})
        try:
            n = int(self.headers.get("Content-Length", "0"))
            if n > 2_000_000:
                return self.send_json(413, {"error": "zu groß"})
            req = json.loads(self.rfile.read(n) or b"{}")
            with LOCK:
                d = load()
                me = who(d, self.client_address[0], self.headers, req)
                extra = apply(d, req.get("op"), req)
                if req.get("op") not in ("login", "push-test", "wish-list"):
                    d["rev"] = d.get("rev", 0) + 1
                    save(d)
                return self.send_json(200, {"ok": True, "data": public(d, me), **extra})
        except PermissionError as e:
            return self.send_json(403, {"error": str(e)})
        except Exception as e:  # noqa
            return self.send_json(400, {"error": str(e)})


def cleanup_removed():
    """Entfernte Funktionen (Abäppeln/Aufgaben) auch aus den gespeicherten Daten löschen."""
    with LOCK:
        d = load()
        ch = False
        if "found" in d or "repairs" in d:
            d.pop("found", None)
            d.pop("repairs", None)
            ch = True
        if d.get("tasks") or d.get("tlog") or "dung" in d:
            d["tasks"], d["tlog"] = [], []
            d.pop("dung", None)
            ch = True
        # Es gibt nur noch eine Einstreu-Sorte: Leinenstroh (Sack)
        pr = d.get("products") or []
        if len(pr) != 1 or pr[0].get("name") != "Leinenstroh":
            keep = next((x for x in pr if x.get("name") == "Leinenstroh"), None)
            d["products"] = [keep or {"id": "ls", "name": "Leinenstroh", "unit": "Sack", "stock": 0, "min": 5}]
            if d.get("sample"):
                d["log"] = [dict(e, pr=d["products"][0]["id"]) for e in d.get("log", [])]
            ch = True
        # Einstreu-Preis (Standard 10 € pro Sack) und alte „bezahlt“-Haken in Zahlungen umwandeln
        for pr in d.get("products") or []:
            if not pr.get("price"):
                pr["price"] = 10.0
                ch = True
        price = float(((d.get("products") or [{}])[0]).get("price") or 10)
        for e in d.get("log", []):
            if e.pop("paid", None):
                d.setdefault("payments", []).append({"id": uid(), "t": e.get("t", 0), "p": e.get("p"), "amt": round(e.get("q", 0) * price, 2)})
                ch = True
        # Abfuhrtermine Radener Str. 12 aus dem gedruckten Abfallkalender 2026 (nur, solange keine eigenen hochgeladen sind)
        if not d.get("waste"):
            d["waste"] = [{"d": x, "k": k, "t": n} for x, k, n in (
                ("2026-12-04", "rest", "Restabfall"), ("2026-12-04", "papier", "Altpapier"),
                ("2026-12-11", "gelb", "Leichtverpackungen"), ("2026-12-18", "rest", "Restabfall"),
                ("2026-12-24", "gelb", "Leichtverpackungen (verschoben)"))]
            ch = True
        # Abfuhrtermine 2027 Radener Str. 12 (aws Schaumburg, Stand 16.12.2026) ergänzen, falls noch keine 2027er da sind
        if d.get("waste") is not None and not any(x.get("d", "") >= "2027" for x in d.get("waste") or []):
            add = [("rest", "Restabfall", m) for m in ['0102', '0115', '0129', '0212', '0226', '0312', '0325', '0409', '0423', '0508', '0522', '0604', '0618', '0702', '0716', '0730', '0813', '0827', '0910', '0924', '1008', '1022', '1105', '1119', '1203', '1217', '1231']] + [("papier", "Altpapier", m) for m in ['0102', '0129', '0226', '0325', '0423', '0522', '0618', '0716', '0813', '0910', '1008', '1105', '1203', '1231']] + [("gelb", "Leichtverpackungen", m) for m in ['0108', '0122', '0205', '0219', '0305', '0319', '0403', '0416', '0430', '0514', '0528', '0611', '0625', '0709', '0723', '0806', '0820', '0903', '0917', '1001', '1015', '1029', '1112', '1126', '1210', '1224']]
            have = {(x.get("d"), x.get("k")) for x in d.get("waste") or []}
            d["waste"] = sorted((d.get("waste") or []) + [{"d": "2027-" + m[:2] + "-" + m[2:], "k": k, "t": n} for k, n, m in add if ("2027-" + m[:2] + "-" + m[2:], k) not in have], key=lambda x: x["d"])
            ch = True
        if ch:
            save(d)


if __name__ == "__main__":
    if len(sys.argv) == 6 and sys.argv[1] == "--waechter":
        waechter(sys.argv[2], int(sys.argv[3]), int(sys.argv[4]), sys.argv[5])
        sys.exit(0)
    load()
    cleanup_removed()
    for fn in (heat_loop, weather_loop, news_loop):
        threading.Thread(target=fn, daemon=True).start()
    print(f"Stall-Tafel läuft: http://localhost:{PORT}")
    ThreadingHTTPServer(("0.0.0.0", PORT), Handler).serve_forever()
