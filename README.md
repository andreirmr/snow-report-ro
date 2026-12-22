# Raport zilnic de zapada (Romania)

Trimite pe WhatsApp, la 06:00 ora Romaniei, unde a nins in ultimele 24 h si cat strat de zapada exista.
Prioritar: Poiana Brasov si Valea Prahovei.

Surse: Open-Meteo (ninsoare 24 h) si Meteo Romania (strat masurat la statii).

## Configurare Twilio (o singura data)
1. Cont Twilio -> Messaging -> Try it out -> Send a WhatsApp message (sandbox).
2. Trimite de pe WhatsApp-ul tau mesajul `join <cuvant-cod>` catre numarul sandbox.
   (Sandbox-ul cere reinnoire la ~72 h de inactivitate; pentru uz permanent se trece pe un expeditor WhatsApp aprobat.)
3. In GitHub: Settings -> Secrets and variables -> Actions -> New repository secret:

| Secret | Exemplu |
|---|---|
| `TWILIO_ACCOUNT_SID` | `ACxxxxxxxx...` |
| `TWILIO_AUTH_TOKEN` | din consola Twilio |
| `TWILIO_WHATSAPP_FROM` | `whatsapp:+14155238886` (numarul sandbox) |
| `WHATSAPP_TO` | `whatsapp:+407xxxxxxxx` (numarul tau) |

## Test
Actions -> "Raport zapada" -> Run workflow. Local: `python snow_report.py` (afiseaza raportul fara sa-l trimita).
