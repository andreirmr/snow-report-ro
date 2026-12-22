#!/usr/bin/env python3
"""Raport zilnic de ninsoare pentru Romania.

Surse:
  1. Open-Meteo  - ninsoare orara (snowfall, cm) + strat de zapada (snow_depth, m)
  2. Meteo Romania (ANM) - strat de zapada masurat la statii ("zapada")

Livrare (variabila de mediu SENDER): print | twilio | telegram
"""
import base64
import json
import os
import re
import sys
import urllib.error
import urllib.parse
import urllib.request
from datetime import datetime
from zoneinfo import ZoneInfo

TZ = ZoneInfo("Europe/Bucharest")
OPEN_METEO = "https://api.open-meteo.com/v1/forecast"
METEO_RO = "https://www.meteoromania.ro/wp-json/meteoapi/v2/starea-vremii"

# nume, lat, lon, statii Meteo Romania apropiate (None = fara statie)
PRIORITY = [
    ("Poiana Brasov", 45.5963, 25.5565, ["PREDEAL"]),
    ("Predeal", 45.5047, 25.5775, ["PREDEAL"]),
    ("Azuga", 45.4500, 25.5533, ["SINAIA 1500"]),
    ("Busteni", 45.4130, 25.5330, ["SINAIA 1500"]),
    ("Sinaia", 45.3500, 25.5500, ["SINAIA 1500"]),
    ("Varful Omu (2500 m)", 45.4455, 25.4570, ["VARFUL OMU"]),
]
OTHERS = [
    ("Paltinis", 45.6500, 23.9400, ["PALTINIS"]),
    ("Balea Lac", 45.6040, 24.6190, ["BALEA LAC"]),
    ("Parang / Ranca", 45.3850, 23.4650, ["PARANG"]),
    ("Straja", 45.3600, 23.3000, None),
    ("Semenic", 45.1300, 22.0300, ["SEMENIC"]),
    ("Stana de Vale", 46.6900, 22.6100, ["STANA DE VALE"]),
    ("Vatra Dornei", 47.3450, 25.3600, None),
    ("Borsa", 47.6500, 24.6600, None),
    ("Durau / Ceahlau", 46.9500, 25.9500, ["CEAHLAU TOACA"]),
    ("Cluj-Napoca", 46.7700, 23.5900, ["CLUJ-NAPOCA"]),
    ("Brasov", 45.6500, 25.6000, ["BRASOV GHIMBAV"]),
    ("Bucuresti", 44.4300, 26.1000, None),
]
# Pragul de la care se considera ca "a nins"
SNOW_MIN_CM = 0.2
# Diferenta (cm) de la care cele 2 surse sunt considerate in dezacord
DISAGREE_CM = 10


def get_json(url, headers=None):
    req = urllib.request.Request(url, headers=headers or {"User-Agent": "snow-report/1.0"})
    with urllib.request.urlopen(req, timeout=30) as r:
        return json.load(r)


def fetch_open_meteo(places):
    q = {
        "latitude": ",".join(str(p[1]) for p in places),
        "longitude": ",".join(str(p[2]) for p in places),
        "hourly": "snowfall,snow_depth",
        "past_days": 1,
        "forecast_days": 1,
        "timezone": "Europe/Bucharest",
    }
    data = get_json(OPEN_METEO + "?" + urllib.parse.urlencode(q))
    if isinstance(data, dict):
        data = [data]
    now = datetime.now(TZ).replace(tzinfo=None, minute=0, second=0, microsecond=0)
    out = {}
    for place, d in zip(places, data):
        times = [datetime.fromisoformat(t) for t in d["hourly"]["time"]]
        snow = d["hourly"]["snowfall"]
        depth = d["hourly"]["snow_depth"]
        last24 = [s or 0 for t, s in zip(times, snow) if 0 < (now - t).total_seconds() / 3600 <= 24]
        idx = max((i for i, t in enumerate(times) if t <= now), default=0)
        out[place[0]] = {
            "snow24": round(sum(last24), 1),
            "depth": round((depth[idx] or 0) * 100),
        }
    return out


def fetch_meteo_ro():
    data = get_json(METEO_RO)
    stations = {}
    for f in data.get("features", []):
        p = f["properties"]
        m = re.match(r"\s*(\d+)\s*cm", p.get("zapada", ""))
        stations[p["nume"]] = {
            "depth": int(m.group(1)) if m else None,
            "raw": p.get("zapada"),
            "phenomenon": p.get("fenomen_e"),
            "temp": p.get("tempe"),
        }
    return stations


def build_rows(places, om, mr):
    rows = []
    for name, _, _, stations in places:
        o = om.get(name, {})
        station, m = None, None
        for s in stations or []:
            if s in mr and mr[s]["depth"] is not None:
                station, m = s, mr[s]
                break
        row = {
            "name": name,
            "snow24": o.get("snow24"),
            "depth_om": o.get("depth"),
            "depth_ro": m["depth"] if m else None,
            "station": station,
            "now": m["phenomenon"] if m and m["phenomenon"] not in (None, "indisponibil") else None,
            "unconfirmed": False,
        }
        if row["depth_om"] is not None and row["depth_ro"] is not None:
            row["unconfirmed"] = abs(row["depth_om"] - row["depth_ro"]) >= DISAGREE_CM
        rows.append(row)
    return rows


def fmt(row):
    parts = []
    s24 = row["snow24"]
    parts.append(f"{s24:g} cm in 24h" if s24 and s24 >= SNOW_MIN_CM else "fara ninsoare noua")
    if row["depth_ro"] is not None:
        parts.append(f"strat {row['depth_ro']} cm (stat. {row['station'].title()})")
        if row["depth_om"] is not None and row["unconfirmed"]:
            parts.append(f"model: {row['depth_om']} cm - neconfirmat")
    elif row["depth_om"] is not None:
        parts.append(f"strat ~{row['depth_om']} cm (model)")
    if row["now"] and "ninsoare" in row["now"]:
        parts.append("ninge acum")
    return f"- {row['name']}: " + ", ".join(parts)


def build_message(prio, others):
    today = datetime.now(TZ).strftime("%d.%m.%Y")
    lines = [f"Raport zapada {today}", "", "PRIORITAR - Poiana Brasov & Valea Prahovei"]
    lines += [fmt(r) for r in prio]
    snowed = [r for r in others if r["snow24"] and r["snow24"] >= SNOW_MIN_CM]
    snowed.sort(key=lambda r: -r["snow24"])
    lines += ["", "Restul tarii - a nins in ultimele 24h"]
    lines += [fmt(r) for r in snowed] or ["- nicaieri in zonele monitorizate"]
    dry = [r for r in others if r not in snowed and (r["depth_ro"] or r["depth_om"] or 0) > 0]
    if dry:
        lines += ["", "Strat existent, fara ninsoare noua"]
        lines += [fmt(r) for r in dry]
    lines += ["", "Surse: Open-Meteo (ninsoare 24h, model) + Meteo Romania (strat masurat la statii)."]
    return "\n".join(lines)


# ---------- livrare ----------
def post_form(url, fields, headers):
    req = urllib.request.Request(url, data=urllib.parse.urlencode(fields).encode(), headers=headers)
    try:
        with urllib.request.urlopen(req, timeout=30) as r:
            return r.read()
    except urllib.error.HTTPError as e:
        # Afiseaza motivul exact dat de serviciu (Twilio/Telegram), nu doar "400 Bad Request"
        print(f"Eroare {e.code} de la {url.split('?')[0].split('/')[2]}: {e.read().decode(errors='replace')}", file=sys.stderr)
        raise SystemExit(1)


def send_twilio(text):
    sid, tok = os.environ["TWILIO_ACCOUNT_SID"], os.environ["TWILIO_AUTH_TOKEN"]
    auth = base64.b64encode(f"{sid}:{tok}".encode()).decode()
    post_form(
        f"https://api.twilio.com/2010-04-01/Accounts/{sid}/Messages.json",
        {"From": os.environ["TWILIO_WHATSAPP_FROM"], "To": os.environ["WHATSAPP_TO"], "Body": text},
        {"Authorization": f"Basic {auth}"},
    )


def send_telegram(text):
    tok = os.environ["TELEGRAM_BOT_TOKEN"]
    post_form(
        f"https://api.telegram.org/bot{tok}/sendMessage",
        {"chat_id": os.environ["TELEGRAM_CHAT_ID"], "text": text},
        {},
    )


def main():
    places = PRIORITY + OTHERS
    om = fetch_open_meteo(places)
    try:
        mr = fetch_meteo_ro()
    except Exception as e:  # sursa 2 poate cadea; raportul tot iese
        print(f"[avertisment] Meteo Romania indisponibil: {e}", file=sys.stderr)
        mr = {}
    rows = build_rows(places, om, mr)
    text = build_message(rows[: len(PRIORITY)], rows[len(PRIORITY):])
    sender = os.environ.get("SENDER", "print")
    if sender == "twilio":
        send_twilio(text)
    elif sender == "telegram":
        send_telegram(text)
    print(text)


if __name__ == "__main__":
    main()
