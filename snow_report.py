#!/usr/bin/env python3
"""Raport zilnic de ninsoare pentru Romania.

Surse:
  1. Open-Meteo  - ninsoare orara (snowfall, cm) + strat de zapada (snow_depth, m)
  2. Meteo Romania (ANM) - strat de zapada masurat la statii ("zapada")

Ruleaza local si afiseaza raportul text. Pagina web se genereaza cu build_page.py.
"""
import json
import re
import sys
import time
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
    for attempt in range(4):  # reincearca la limita de cereri (429) sau eroare temporara de server
        try:
            with urllib.request.urlopen(req, timeout=30) as r:
                return json.load(r)
        except urllib.error.HTTPError as ex:
            if ex.code not in (429, 500, 502, 503, 504) or attempt == 3:
                raise
            time.sleep(15 * (attempt + 1))


def _f(v):
    try:
        return float(v)
    except (TypeError, ValueError):
        return None


def _r(v):
    return None if v is None else round(v)


def fetch_open_meteo(places):
    q = {
        "latitude": ",".join(str(p[1]) for p in places),
        "longitude": ",".join(str(p[2]) for p in places),
        "hourly": "snowfall,snow_depth,temperature_2m,wind_speed_10m,wind_gusts_10m,visibility,weather_code",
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
            "temp": d["hourly"]["temperature_2m"][idx],
            "wind": _r(d["hourly"]["wind_speed_10m"][idx]),
            "gust": _r(d["hourly"]["wind_gusts_10m"][idx]),
            "vis": d["hourly"]["visibility"][idx],
            "wcode": d["hourly"]["weather_code"][idx],
        }
    return out


def fetch_forecast(places, days=5):
    """Prognoza zilnica pe urmatoarele `days` zile (fara azi). Doar Open-Meteo."""
    q = {
        "latitude": ",".join(str(p[1]) for p in places),
        "longitude": ",".join(str(p[2]) for p in places),
        "daily": "temperature_2m_max,temperature_2m_min,snowfall_sum,precipitation_probability_max,wind_gusts_10m_max",
        "forecast_days": days + 1,
        "timezone": "Europe/Bucharest",
    }
    data = get_json(OPEN_METEO + "?" + urllib.parse.urlencode(q))
    if isinstance(data, dict):
        data = [data]
    out = {}
    for place, d in zip(places, data):
        dd = d["daily"]
        out[place[0]] = [
            {
                "date": dd["time"][i],
                "tmax": dd["temperature_2m_max"][i],
                "tmin": dd["temperature_2m_min"][i],
                "snow": None if dd["snowfall_sum"][i] is None else round(dd["snowfall_sum"][i], 1),
                "prob": dd["precipitation_probability_max"][i],
                "gust": _r(dd["wind_gusts_10m_max"][i]),
            }
            for i in range(1, len(dd["time"]))
        ]
    return out


def fetch_meteo_ro():
    data = get_json(METEO_RO)
    stations = {}
    for f in data.get("features", []):
        p = f["properties"]
        m = re.match(r"\s*(\d+)\s*cm", p.get("zapada", ""))
        w = re.match(r"\s*([\d.]+)\s*m/s(?:\s*,\s*directia\s*:\s*(\w+))?", p.get("vant") or "")
        stations[p["nume"]] = {
            "wind": round(float(w.group(1)) * 3.6) if w else None,  # m/s -> km/h
            "wind_dir": w.group(2) if w else None,
            "depth": int(m.group(1)) if m else None,
            "raw": p.get("zapada"),
            "phenomenon": p.get("fenomen_e"),
            "temp": _f(p.get("tempe")),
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
        st_any = next((mr[s] for s in stations or [] if s in mr), None)  # orice statie, pt. vant/ceata
        phen = st_any["phenomenon"] if st_any else None
        if phen and "ceata" in phen:
            fog = "măsurat"
        elif o.get("wcode") in (45, 48) or (o.get("vis") is not None and o["vis"] < 1000):
            fog = "model"
        else:
            fog = None
        if st_any and st_any["wind"] is not None:
            wind, wind_dir, wind_src = st_any["wind"], st_any["wind_dir"], "măsurat"
        else:
            wind, wind_dir, wind_src = o.get("wind"), None, "model"
        if st_any and st_any["temp"] is not None:
            temp, temp_src = st_any["temp"], "măsurat"
        else:
            temp, temp_src = o.get("temp"), "model"
        row = {
            "name": name,
            "snow24": o.get("snow24"),
            "depth_om": o.get("depth"),
            "depth_ro": m["depth"] if m else None,
            "station": station,
            "now": m["phenomenon"] if m and m["phenomenon"] not in (None, "indisponibil") else None,
            "unconfirmed": False,
            "wind": wind, "wind_dir": wind_dir, "wind_src": wind_src,
            "gust": o.get("gust"), "fog": fog,
            "temp": temp, "temp_src": temp_src,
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
    if row["temp"] is not None:
        parts.append(f"{row['temp']:.1f} C")
    if row["wind"] is not None:
        w = f"vant {row['wind']} km/h" + (f" {row['wind_dir']}" if row["wind_dir"] else "")
        if row["gust"] is not None:
            w += f", rafale {row['gust']} km/h"
        parts.append(w)
    if row["fog"]:
        parts.append("ceata" + (" (model)" if row["fog"] == "model" else ""))
    return f"- {row['name']}: " + ", ".join(parts)


RO_DAYS = ["lu", "ma", "mi", "jo", "vi", "sa", "du"]


def day_label(iso):
    d = datetime.fromisoformat(iso)
    return f"{RO_DAYS[d.weekday()]} {d.day:02d}.{d.month:02d}"


def fmt_forecast(name, days):
    cells = []
    for f in days:
        c = f"{day_label(f['date'])} {round(f['tmin'])}/{round(f['tmax'])} C"
        if f["snow"] and f["snow"] >= SNOW_MIN_CM:
            c += f", {f['snow']:g} cm zapada"
        cells.append(c)
    return f"- {name}: " + " | ".join(cells)


def build_message(prio, others, forecast=None):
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
    if forecast:
        lines += ["", "Prognoza 5 zile (Open-Meteo, min/max)"]
        lines += [fmt_forecast(r["name"], forecast[r["name"]]) for r in prio if r["name"] in forecast]
    lines += ["", "Surse: Open-Meteo (ninsoare 24h, rafale, model) + Meteo Romania (strat, vant, ceata masurate la statii). Vantul si ceata sunt valori de acum."]
    return "\n".join(lines)


def main():
    places = PRIORITY + OTHERS
    om = fetch_open_meteo(places)
    try:
        mr = fetch_meteo_ro()
    except Exception as e:  # sursa 2 poate cadea; raportul tot iese
        print(f"[avertisment] Meteo Romania indisponibil: {e}", file=sys.stderr)
        mr = {}
    rows = build_rows(places, om, mr)
    try:
        fc = fetch_forecast(places)
    except Exception as e:
        print(f"[avertisment] Prognoza indisponibila: {e}", file=sys.stderr)
        fc = None
    text = build_message(rows[: len(PRIORITY)], rows[len(PRIORITY):], fc)
    print(text)


if __name__ == "__main__":
    main()
