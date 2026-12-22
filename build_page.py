#!/usr/bin/env python3
"""Genereaza index.html (pagina publica cu raportul de zapada) din aceleasi surse ca snow_report.py.

Design: citit pe telefon fara derulare laterala. Zonele prioritare sunt carduri compacte,
prognoza are 5 coloane care incap pe ecran, restul zonelor sunt intr-un tabel scurt si o sectiune pliabila.
"""
import html
import os
import sys
from datetime import datetime

import snow_report as s

DISPLAY = {
    "Poiana Brasov": "Poiana Brașov", "Busteni": "Bușteni",
    "Varful Omu (2500 m)": "Vârful Omu (2.500 m)", "Paltinis": "Păltiniș",
    "Balea Lac": "Bâlea Lac", "Parang / Ranca": "Parâng / Rânca",
    "Stana de Vale": "Stâna de Vale", "Borsa": "Borșa",
    "Durau / Ceahlau": "Durău / Ceahlău", "Brasov": "Brașov", "Bucuresti": "București",
}
STATION = {"PREDEAL": "Predeal", "SINAIA 1500": "Sinaia 1500", "VARFUL OMU": "Vf. Omu"}
e = html.escape


def num(v, d=1):
    """Numar cu zecimala virgula si minus tipografic; fara '-0'."""
    if v is None:
        return "–"
    t = f"{v:.{d}f}"
    if float(t) == 0:
        return "0"
    if "." in t:
        t = t.rstrip("0").rstrip(".")
    return t.replace("-", "−").replace(".", ",")


def name_of(r):
    return DISPLAY.get(r["name"], r["name"])


def snow24(r):
    v = r["snow24"]
    return v if v is not None and v >= s.SNOW_MIN_CM else 0


def depth(r):
    """(valoare, masurat?) - masuratoarea are prioritate fata de model."""
    if r["depth_ro"] is not None:
        return r["depth_ro"], True
    return r["depth_om"], False


def tilde(measured):
    return "" if measured else "~"


def wind_line(r):
    if r["wind"] is None:
        return ""
    w = f"Vânt {tilde(r['wind_src'] == 'măsurat')}{r['wind']} km/h" + (f" {r['wind_dir']}" if r["wind_dir"] else "")
    if r["gust"] is not None:
        w += f" · rafale ~{r['gust']} km/h"
    return w


def pills(r):
    out = ""
    if r["now"] and "ninsoare" in r["now"]:
        out += '<span class="pill">ninge acum</span>'
    if r["fog"]:
        out += f'<span class="pill fog">ceață{" ~" if r["fog"] == "model" else ""}</span>'
    return out


def card(r):
    d, measured = depth(r)
    sn = snow24(r)
    warn = (f'<p class="warn">⚠ Model: {r["depth_om"]} cm, neconfirmat</p>' if r["unconfirmed"] else "")
    return f"""<article class="card">
<h3>{e(name_of(r))}{pills(r)}</h3>
<div class="big">
<div><b class="{'on' if sn else 'off'}">{num(sn)} cm</b><small>nou, 24 h</small></div>
<div><b>{tilde(measured)}{num(d, 0)} cm</b><small>strat</small></div>
<div><b>{tilde(r['temp_src'] == 'măsurat')}{num(r['temp'])}°</b><small>temp.</small></div>
</div>
<p class="meta">{e(wind_line(r))}</p>{warn}</article>"""


def summary(prio, forecast):
    p = prio[0]
    d, measured = depth(p)
    sn = snow24(p)
    first = (f"{name_of(p)} acum: strat {tilde(measured)}{num(d, 0)} cm, {tilde(p['temp_src'] == 'măsurat')}{num(p['temp'])} °C, "
             + (f"a nins {num(sn)} cm în ultimele 24 h." if sn else "fără ninsoare nouă în ultimele 24 h."))
    days = [f for f in forecast.get(p["name"], []) if f["snow"] and f["snow"] >= 0.5]
    if forecast.get(p["name"]):
        second = ("Prognoză: ninsoare " + ", ".join(f"{s.day_label(f['date'])} ({num(f['snow'])} cm)" for f in days) + "."
                  if days else "Prognoză: fără ninsoare semnificativă în următoarele 5 zile.")
    else:
        second = ""
    return f'<p class="sum"><strong>Pe scurt.</strong> {e(first)} {e(second)}</p>'


def fc_table(rows, forecast, with_head=True):
    rows = [r for r in rows if r["name"] in forecast]
    if not rows:
        return ""
    head = ""
    if with_head:
        head = "<thead><tr>" + "".join(f"<th scope='col'>{e(s.day_label(f['date']))}</th>" for f in forecast[rows[0]["name"]]) + "</tr></thead>"
    body = ""
    for r in rows:
        cells = ""
        for f in forecast[r["name"]]:
            sn = f["snow"] if f["snow"] and f["snow"] >= s.SNOW_MIN_CM else 0
            snow = f'<span class="snow">{num(sn)} cm</span>' if sn else '<span class="dry">–</span>'
            cells += f"<td><b>{num(f['tmin'], 0)}…{num(f['tmax'], 0)}°</b>{snow}</td>"
        body += f'<tr class="z"><th colspan="5" scope="colgroup">{e(name_of(r))}</th></tr><tr class="c">{cells}</tr>'
    return f'<table class="fct">{head}<tbody>{body}</tbody></table>'


def row(r):
    d, measured = depth(r)
    flag = " ⚠" if r["unconfirmed"] else ""
    sn = snow24(r)
    wind = "–" if r["wind"] is None else f"{r['wind']} / {r['gust'] if r['gust'] is not None else '–'}"
    tag = ' <span class="pill fog">ceață</span>' if r["fog"] else ""
    return (f'<tr><th scope="row">{e(name_of(r))}{tag}</th>'
            f'<td class="{"on" if sn else "off"}">{num(sn)}</td>'
            f'<td>{tilde(measured)}{num(d, 0)}{flag}</td>'
            f'<td>{tilde(r["temp_src"] == "măsurat")}{num(r["temp"])}°</td>'
            f'<td>{wind}</td></tr>')


def stations_note():
    groups = {}
    for name, _, _, st in s.PRIORITY:
        if st:
            groups.setdefault(st[0], []).append(DISPLAY.get(name, name))
    return "; ".join(f"{', '.join(v)}: stația {STATION.get(k, k.title())}" for k, v in groups.items())


def main(out="index.html"):
    places = s.PRIORITY + s.OTHERS
    om = s.fetch_open_meteo(places)
    try:
        forecast = s.fetch_forecast(places)
    except Exception as ex:
        print("Prognoza indisponibila:", ex, file=sys.stderr)
        forecast = {}
    try:
        mr = s.fetch_meteo_ro()
    except Exception as ex:
        print("Meteo Romania indisponibil:", ex, file=sys.stderr)
        mr = {}
    rows = s.build_rows(places, om, mr)
    prio, others = rows[: len(s.PRIORITY)], rows[len(s.PRIORITY):]
    others = sorted(others, key=lambda r: (-snow24(r), -(depth(r)[0] or 0)))
    stamp = datetime.now(s.TZ).strftime("%d.%m.%Y, ora %H:%M")

    fc_main = fc_table(prio, forecast)
    fc_more = fc_table(others, forecast, with_head=False)
    forecast_html = ""
    if fc_main:
        forecast_html = f"<h2>Prognoză 5 zile</h2>{fc_main}"
        if fc_more:
            forecast_html += f'<details><summary>Prognoză pentru restul zonelor ({len(others)})</summary>{fc_more}</details>'

    page = (TEMPLATE
            .replace("%%STAMP%%", stamp)
            .replace("%%SUMMARY%%", summary(prio, forecast))
            .replace("%%CARDS%%", "\n".join(card(r) for r in prio))
            .replace("%%FORECAST%%", forecast_html)
            .replace("%%ROWS%%", "\n".join(row(r) for r in others))
            .replace("%%STATIONS%%", e(stations_note()))
            .replace("%%DIFF%%", str(s.DISAGREE_CM)))
    os.makedirs(os.path.dirname(out) or ".", exist_ok=True)
    open(out, "w", encoding="utf-8").write(page)
    print("scris", out)


TEMPLATE = """<!DOCTYPE html>
<html lang="ro">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Raport zăpadă România</title>
<meta name="claude:search" content="Pagină cu raportul zilnic de zăpadă din România: ninsoarea din ultimele 24 de ore, stratul de zăpadă, temperatura, vântul și ceața în Poiana Brașov, Valea Prahovei și alte zone montane, plus prognoza pe 5 zile. Cardurile compacte arată zonele prioritare, un tabel scurt arată restul țării. Se mai poate numi buletin de zăpadă sau stare a pârtiilor.">
<link rel="preconnect" href="https://fonts.googleapis.com">
<link href="https://fonts.googleapis.com/css2?family=Fraunces:opsz,wght@9..144,600&family=Source+Sans+3:wght@400;600&display=swap" rel="stylesheet">
<style>
/* Plan: albastru de iarnă pe fundal rece; fără derulare laterală. Rezumat sus, carduri compacte pe 2 coloane, prognoză cu 5 coloane. */
:root {
  --bg: #eef3f8; --surface: #ffffff; --ink: #14222f; --muted: #5a6b7a;
  --line: #d3dde7; --accent: #1b5f93; --warn: #9a5b00; --warn-bg: #fff2d9;
  --display: "Fraunces", Georgia, serif; --body: "Source Sans 3", system-ui, sans-serif;
  color-scheme: light;
}
@media (prefers-color-scheme: dark) {
  :root:not([data-theme="light"]) {
    --bg: #0e1822; --surface: #16242f; --ink: #e8f0f6; --muted: #98aab8;
    --line: #2a3b49; --accent: #7cc0f0; --warn: #f0c070; --warn-bg: #3a2c10; color-scheme: dark;
  }
}
:root[data-theme="dark"] {
  --bg: #0e1822; --surface: #16242f; --ink: #e8f0f6; --muted: #98aab8;
  --line: #2a3b49; --accent: #7cc0f0; --warn: #f0c070; --warn-bg: #3a2c10; color-scheme: dark;
}
* { box-sizing: border-box; }
body { margin: 0; background: var(--bg); color: var(--ink); font: 16px/1.4 var(--body); }
main { max-width: 960px; margin: 0 auto; padding: 16px 12px 32px; }
h1 { font: 600 clamp(24px, 6vw, 36px)/1.1 var(--display); margin: 0 0 2px; text-wrap: balance; }
h2 { font: 600 19px/1.2 var(--display); margin: 22px 0 8px; text-wrap: balance; }
.stamp { color: var(--muted); margin: 0; font-size: 14px; }
.sum { background: var(--surface); border: 1px solid var(--line); border-left: 4px solid var(--accent); border-radius: 8px; padding: 10px 12px; margin: 12px 0 0; }
.grid { display: grid; grid-template-columns: 1fr 1fr; gap: 8px; }
@media (min-width: 700px) { .grid { grid-template-columns: repeat(3, 1fr); } }
.card { background: var(--surface); border: 1px solid var(--line); border-radius: 8px; padding: 10px; min-width: 0; }
.card:first-child { grid-column: 1 / -1; border-left: 4px solid var(--accent); }
@media (max-width: 699px) { .card:last-child:nth-child(even) { grid-column: 1 / -1; } }
.card h3 { margin: 0 0 6px; font-size: 16px; display: flex; gap: 6px; align-items: center; flex-wrap: wrap; }
.big { display: flex; justify-content: space-between; gap: 6px; }
.big b { display: block; font: 600 19px/1.1 var(--display); font-variant-numeric: tabular-nums; white-space: nowrap; }
.card:first-child .big { justify-content: flex-start; gap: 28px; }
.card:first-child .big b { font-size: 26px; }
.big small { color: var(--muted); font-size: 12px; }
.off { color: var(--muted); }
.on { color: var(--accent); }
.meta { margin: 6px 0 0; font-size: 13px; color: var(--muted); }
.warn { background: var(--warn-bg); color: var(--warn); font-size: 12px; padding: 2px 6px; border-radius: 6px; margin: 6px 0 0; }
.pill { background: var(--accent); color: var(--bg); font-size: 11px; font-weight: 600; padding: 1px 7px; border-radius: 99px; white-space: nowrap; }
.pill.fog { background: var(--muted); }
table { border-collapse: collapse; width: 100%; background: var(--surface); border: 1px solid var(--line); border-radius: 8px; overflow: hidden; font-size: 14px; }
th, td { padding: 6px 8px; border-bottom: 1px solid var(--line); text-align: left; }
thead th { font-size: 12px; color: var(--muted); font-weight: 600; vertical-align: bottom; }
tbody tr:last-child > * { border-bottom: 0; }
.fct th, .fct td { text-align: center; }
.fct tr.z th { text-align: left; background: var(--bg); font-size: 13px; padding: 4px 8px; }
.fct td { vertical-align: top; width: 20%; padding: 4px 2px 6px; }
.fct td b { display: block; font-size: 13px; font-variant-numeric: tabular-nums; white-space: nowrap; }
.fct td span { display: block; font-size: 12px; }
.fct .snow { color: var(--accent); font-weight: 600; }
.fct .dry { color: var(--muted); }
.rest th { font-weight: 600; }
.rest td, .rest thead th:not(:first-child) { text-align: right; font-variant-numeric: tabular-nums; white-space: nowrap; }
details { margin-top: 8px; }
summary { cursor: pointer; color: var(--accent); font-weight: 600; padding: 6px 0; }
details .fct { margin-top: 4px; }
.note { color: var(--muted); font-size: 12.5px; margin: 20px 0 0; }
.note + .note { margin-top: 6px; }
:focus-visible { outline: 3px solid var(--accent); outline-offset: 2px; }
</style>
</head>
<body>
<main>
<h1>Raport zăpadă România</h1>
<p class="stamp">Actualizat %%STAMP%%</p>
%%SUMMARY%%

<h2>Poiana Brașov și Valea Prahovei</h2>
<section class="grid">
%%CARDS%%
</section>

%%FORECAST%%

<h2>Restul țării</h2>
<table class="rest">
<thead><tr><th scope="col">Zonă</th><th scope="col">Nou 24 h<br>(cm)</th><th scope="col">Strat<br>(cm)</th><th scope="col">Temp.</th><th scope="col">Vânt / rafale<br>(km/h)</th></tr></thead>
<tbody>
%%ROWS%%
</tbody>
</table>

<p class="note"><strong>~</strong> înseamnă valoare estimată de model; fără ~ este măsurată la stația Meteo România. Ninsoarea din 24 h, rafalele și prognoza sunt mereu din modelul Open-Meteo. Vântul, ceața și temperatura sunt cele din momentul generării paginii.</p>
<p class="note">Stații folosite: %%STATIONS%%. ⚠ înseamnă că modelul și stația diferă cu %%DIFF%% cm sau mai mult. Prognoza vine dintr-o singură sursă și devine mai nesigură după 3 zile; pe vârfuri, temperatura poate diferi cu câteva grade față de model.</p>
</main>
</body>
</html>
"""

if __name__ == "__main__":
    main(*sys.argv[1:])
