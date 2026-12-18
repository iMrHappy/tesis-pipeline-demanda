"""
guardia_diaria.py (v3.5)
Decide que fechas capturar hoy (fecha de Lima) y se lo dice al workflow.
Escribe en $GITHUB_OUTPUT:
  ya_corrio=true|false   (true si no queda nada valido por capturar)
  offsets=0|3|0,3        (solo los dias pendientes y validos)

Reglas:
  - D+0 (offset 0): vale a cualquier hora, pero no despues de las 19:00 Lima (la fecha ya paso en UTC).
  - D+3 (offset >= 1): solo vale desde HORA_MIN_D3 (11:30 Lima). La vista de prediccion exige fotos
    entre 60 y 84 h antes de la salida: una captura a la hora T cubre salidas entre T-12 h y T+12 h.
    Capturando de madrugada se pierden las salidas de la tarde y la noche.

Ubicacion: src/guardia_diaria.py
"""

import os
from datetime import datetime, timedelta
from zoneinfo import ZoneInfo

from dotenv import load_dotenv
from sqlalchemy import create_engine, text

from test_apify import OFFSETS, fecha_pasada_en_utc

load_dotenv()

HORA_MIN_D3 = float(os.getenv("HORA_MIN_D3") or "11.5")   # 11:30 Lima

ahora = datetime.now(ZoneInfo("America/Lima"))
hoy = ahora.date()
hora = ahora.hour + ahora.minute / 60

fechas = {o: (hoy + timedelta(days=o)).isoformat() for o in OFFSETS}

engine = create_engine(os.getenv("DATABASE_URL"))
with engine.connect() as conn:
    filas = conn.execute(
        text(
            "SELECT DISTINCT date_of_journey FROM raw.redbus_services_raw "
            "WHERE (extraction_timestamp AT TIME ZONE 'America/Lima')::date = :hoy"
        ),
        {"hoy": hoy},
    ).fetchall()
capturadas = {str(r[0])[:10] for r in filas}

validos = []
for o, f in fechas.items():
    if f in capturadas:
        continue
    if fecha_pasada_en_utc(f):
        print(f"::warning::D+{o} ({f}) ya no se puede capturar hoy (desfase UTC).")
        continue
    if o >= 1 and hora < HORA_MIN_D3:
        print(f"::warning::D+{o} ({f}) no se captura a las {ahora:%H:%M} Lima: antes de las "
              f"{int(HORA_MIN_D3)}:{int(round((HORA_MIN_D3 % 1) * 60)):02d} dejaria fuera las salidas de tarde y noche.")
        continue
    validos.append(o)

completo = len(validos) == 0
print(f"Hoy (Lima) {hoy} {ahora:%H:%M}: capturadas {sorted(capturadas)} | por capturar offsets {validos} -> "
      f"{'nada que hacer' if completo else 'se ejecuta la ingesta'}")

salida = os.getenv("GITHUB_OUTPUT")
if salida:
    with open(salida, "a", encoding="utf-8") as f:
        f.write(f"ya_corrio={'true' if completo else 'false'}\n")
        f.write(f"offsets={','.join(str(o) for o in validos)}\n")