#!/usr/bin/env python3
"""Genereaza index.html (pagina publica cu raportul de zapada) din aceleasi surse ca snow_report.py."""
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
STATION = {"PREDEAL": "Predeal", "SINAIA 1500": "Sinaia 1500", "VARFUL OMU": "Vf. Omu",
           "PALTINIS": "Păltiniș", "BALEA LAC": "Bâlea Lac", "PARANG": "Parâng",
           "SEMENIC": "Semenic", "STANA DE VALE": "Stâna de Vale", "CEAHLAU TOACA": "Ceahlău Toaca",
           "CLUJ-NAPOCA": "Cluj-Napoca", "BRASOV GHIMBAV": "Brașov Ghimbav"}
e = html.escape


def n(v, unit="cm"):
    return "–" if v is None else f"{v:g} {unit}"


def snow24(r):
    v = r["snow24"]
    return v if v is not None and v >= s.SNOW_MIN_CM else 0


def depth(r):
    """(valoare, sursa) - masuratoarea are prioritate fata de model."""
    if r["depth_ro"] is not None:
        return r["depth_ro"], "măsurat, stația " + STATION.get(r["station"], r["station"].title())
    if r["depth_om"] is not None:
        return r["depth_om"], "estimat (model)"
    return None, ""


def temp_txt(r):
    return "–" if r["temp"] is None else f"{r['temp']:.1f}".replace(".", ",") + " °C"


def fc_cell(f):
    snow = f["snow"] if f["snow"] and f["snow"] >= s.SNOW_MIN_CM else 0
    t = f"{round(f['tmin'])}…{round(f['tmax'])}°".replace("-", "−")
    sn = f'<span class="snow">{snow:g} cm zăpadă</span>' if snow else '<span class="dry">fără zăpadă</span>'
    return f'<td class="fc"><b>{t}</b>{sn}<span class="dry">rafale {f["gust"]} km/h</span></td>'


def fc_table(rows, forecast):
    first = next((forecast[r["name"]] for r in rows if r["name"] in forecast), None)
    if not first:
        return ""
    head = "".join(f'<th scope="col">{e(s.day_label(f["date"]))}</th>' for f in first)
    body = "".join(
        f'<tr><th scope="row">{e(DISPLAY.get(r["name"], r["name"]))}</th>'
        + "".join(fc_cell(f) for f in forecast[r["name"]]) + "</tr>"
        for r in rows if r["name"] in forecast
    )
    return (f'<h2>Prognoză 5 zile</h2><div class="wrap"><table class="fct"><thead><tr><th scope="col">Zonă</th>{head}'
            f'</tr></thead><tbody>{body}</tbody></table></div>'
            '<p class="note">Temperatura minimă…maximă a zilei, ninsoarea totală și rafalele maxime. Prognoza vine dintr-o singură sursă (Open-Meteo) și devine mai nesigură după 3 zile. Pe vârfuri, diferența de altitudine față de model poate schimba temperatura cu câteva grade.</p>')


def wind_txt(r):
    if r["wind"] is None:
        return "–"
    s = f"{r['wind']} km/h" + (f" {r['wind_dir']}" if r["wind_dir"] else "")
    if r["gust"] is not None:
        s += f", rafale {r['gust']} km/h"
    return s


def wind_src(r):
    return "" if r["wind"] is None else ("vânt măsurat, rafale model" if r["wind_src"] == "măsurat" else "vânt și rafale: model")


def fog_txt(r):
    if not r["fog"]:
        return ""
    return "ceață" + (" (estimat)" if r["fog"] == "model" else "")


def card(r):
    d, src = depth(r)
    warn = ""
    if r["unconfirmed"]:
        warn = f'<p class="warn">Modelul arată {r["depth_om"]} cm: neconfirmat</p>'
    now = '<span class="pill">ninge acum</span>' if r["now"] and "ninsoare" in r["now"] else ""
    return f"""<article class="card">
<h3>{e(DISPLAY.get(r['name'], r['name']))} {now}</h3>
<dl><div><dt>Ninsoare, 24 h</dt><dd class="{'on' if snow24(r) else 'off'}">{n(snow24(r))}</dd></div>
<div><dt>Strat de zăpadă</dt><dd>{n(d)}</dd></div>
<div><dt>Temperatură</dt><dd>{e(temp_txt(r))}</dd></div></dl>
<p class="wind"><strong>Vânt:</strong> {e(wind_txt(r))} {f'<span class="pill fog">{fog_txt(r)}</span>' if r['fog'] else ''}</p>
<p class="src">{e(src)}; {e(wind_src(r))}; temperatura: {'măsurată' if r['temp_src'] == 'măsurat' else 'model'}</p>{warn}</article>"""


def row(r):
    d, src = depth(r)
    flag = " ⚠" if r["unconfirmed"] else ""
    now = " · ninge acum" if r["now"] and "ninsoare" in r["now"] else ""
    return (f'<tr><th scope="row">{e(DISPLAY.get(r["name"], r["name"]))}{now}</th>'
            f'<td class="num">{n(snow24(r))}</td><td class="num">{n(d)}{flag}</td><td class="num">{e(temp_txt(r))}</td>'
            f'<td class="num">{e(wind_txt(r))}</td><td>{e(fog_txt(r))}</td>'
            f'<td class="src">{e(src)}</td></tr>')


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
    now = datetime.now(s.TZ)
    stamp = now.strftime("%d.%m.%Y, ora %H:%M")
    page = TEMPLATE.format(
        stamp=stamp,
        cards="\n".join(card(r) for r in prio),
        forecast=fc_table(prio + others, forecast),
        rows="\n".join(row(r) for r in others),
        diff=s.DISAGREE_CM,
    )
    os.makedirs(os.path.dirname(out) or ".", exist_ok=True)
    open(out, "w", encoding="utf-8").write(page)
    print("scris", out)


TEMPLATE = """<!DOCTYPE html>
<html lang="ro">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Raport zăpadă România</title>
<meta name="claude:search" content="Pagină cu raportul zilnic de zăpadă din România: ninsoarea din ultimele 24 de ore și stratul de zăpadă în stațiunile din Poiana Brașov, Valea Prahovei și alte zone montane. Cardurile arată zonele prioritare, un tabel arată restul țării. Se mai poate numi buletin de zăpadă sau stare a pârtiilor.">
<link rel="preconnect" href="https://fonts.googleapis.com">
<link href="https://fonts.googleapis.com/css2?family=Fraunces:opsz,wght@9..144,600&family=Source+Sans+3:wght@400;600&display=swap" rel="stylesheet">
<style>
/* Plan: albastru de iarnă pe fundal rece, cifre mari pentru citire rapidă; carduri sus, tabel jos. */
:root {{
  --bg: #eef3f8; --surface: #ffffff; --ink: #14222f; --muted: #5a6b7a;
  --line: #d3dde7; --accent: #1b5f93; --warn: #9a5b00; --warn-bg: #fff2d9;
  --display: "Fraunces", Georgia, serif; --body: "Source Sans 3", system-ui, sans-serif;
  color-scheme: light;
}}
@media (prefers-color-scheme: dark) {{
  :root:not([data-theme="light"]) {{
    --bg: #0e1822; --surface: #16242f; --ink: #e8f0f6; --muted: #98aab8;
    --line: #2a3b49; --accent: #7cc0f0; --warn: #f0c070; --warn-bg: #3a2c10; color-scheme: dark;
  }}
}}
:root[data-theme="dark"] {{
  --bg: #0e1822; --surface: #16242f; --ink: #e8f0f6; --muted: #98aab8;
  --line: #2a3b49; --accent: #7cc0f0; --warn: #f0c070; --warn-bg: #3a2c10; color-scheme: dark;
}}
* {{ box-sizing: border-box; }}
body {{ margin: 0; background: var(--bg); color: var(--ink); font: 17px/1.5 var(--body); }}
main {{ max-width: 960px; margin: 0 auto; padding: 28px 16px 48px; }}
h1 {{ font: 600 clamp(28px, 6vw, 42px)/1.1 var(--display); margin: 0 0 6px; text-wrap: balance; }}
h2 {{ font: 600 22px/1.2 var(--display); margin: 36px 0 14px; text-wrap: balance; }}
.stamp {{ color: var(--muted); margin: 0; }}
.grid {{ display: grid; grid-template-columns: repeat(auto-fill, minmax(260px, 1fr)); gap: 14px; }}
.card {{ background: var(--surface); border: 1px solid var(--line); border-radius: 10px; padding: 16px; }}
.card:first-child {{ grid-column: 1 / -1; border-left: 4px solid var(--accent); }}
.card h3 {{ margin: 0 0 10px; font-size: 19px; display: flex; gap: 8px; align-items: center; flex-wrap: wrap; }}
dl {{ display: flex; flex-wrap: wrap; gap: 8px 24px; margin: 0; }}
dt {{ color: var(--muted); font-size: 14px; }}
dd {{ margin: 0; font: 600 30px/1.1 var(--display); font-variant-numeric: tabular-nums; }}
dd.off {{ color: var(--muted); }}
.src {{ color: var(--muted); font-size: 14px; margin: 10px 0 0; }}
.wind {{ margin: 10px 0 0; }}
.pill.fog {{ background: var(--muted); }}
.fct {{ min-width: 720px; }}
td.fc {{ vertical-align: top; white-space: nowrap; }}
td.fc b {{ display: block; font-variant-numeric: tabular-nums; }}
td.fc span {{ display: block; font-size: 13px; color: var(--muted); }}
td.fc .snow {{ color: var(--accent); font-weight: 600; }}
.warn {{ background: var(--warn-bg); color: var(--warn); font-size: 14px; padding: 4px 8px; border-radius: 6px; margin: 8px 0 0; }}
.pill {{ background: var(--accent); color: var(--bg); font-size: 12px; font-weight: 600; padding: 2px 8px; border-radius: 99px; }}
.wrap {{ overflow-x: auto; background: var(--surface); border: 1px solid var(--line); border-radius: 10px; }}
table {{ border-collapse: collapse; width: 100%; min-width: 860px; }}
th, td {{ text-align: left; padding: 10px 14px; border-bottom: 1px solid var(--line); }}
thead th {{ font-size: 14px; color: var(--muted); font-weight: 600; }}
tbody tr:last-child th, tbody tr:last-child td {{ border-bottom: 0; }}
td.num {{ font-variant-numeric: tabular-nums; white-space: nowrap; }}
td.src {{ font-size: 14px; margin: 0; }}
.note {{ color: var(--muted); font-size: 14px; margin-top: 24px; }}
:focus-visible {{ outline: 3px solid var(--accent); outline-offset: 2px; }}
</style>
</head>
<body>
<main>
<h1>Raport zăpadă România</h1>
<p class="stamp">Actualizat {stamp}</p>

<h2>Poiana Brașov și Valea Prahovei</h2>
<section class="grid">
{cards}
</section>

{forecast}

<h2>Restul țării</h2>
<div class="wrap">
<table>
<thead><tr><th scope="col">Zonă</th><th scope="col">Ninsoare, 24 h</th><th scope="col">Strat de zăpadă</th><th scope="col">Temperatură</th><th scope="col">Vânt și rafale</th><th scope="col">Ceață</th><th scope="col">Sursă strat</th></tr></thead>
<tbody>
{rows}
</tbody>
</table>
</div>

<p class="note">Ninsoarea din ultimele 24 h și rafalele vin din modelul Open-Meteo. Vântul, ceața și stratul de zăpadă sunt măsurate la stațiile Meteo România acolo unde există una în apropiere. Vântul și ceața sunt valorile din momentul generării paginii. Fără stație în apropiere, valorile sunt estimate de model. Semnul ⚠ și mențiunea „neconfirmat” apar când cele două surse diferă cu {diff} cm sau mai mult. Pentru Poiana Brașov se folosește stația Predeal, cea mai apropiată.</p>
</main>
</body>
</html>
"""

if __name__ == "__main__":
    main(*sys.argv[1:])
