import json, os, time
import psycopg2, requests
from psycopg2.extras import execute_values

CITIES = {"Alger": (36.75, 3.06), "Oran": (35.70, -0.63), "Tlemcen": (34.88, -1.32),
          "Constantine": (36.37, 6.61), "Annaba": (36.90, 7.77), "Sétif": (36.19, 5.41),
          "Ghardaïa": (32.49, 3.67), "Ouargla": (31.95, 5.33), "Béchar": (31.62, -2.22),
          "Adrar": (27.87, -0.29), "Tamanrasset": (22.79, 5.53)}
FIELDS = "temperature_2m,relative_humidity_2m,wind_speed_10m,weather_code"

data = []
for attempt in range(3):
    try:
        r = requests.get("https://api.open-meteo.com/v1/forecast", timeout=(10, 20), params={
            "latitude": ",".join(str(a) for a, _ in CITIES.values()),
            "longitude": ",".join(str(b) for _, b in CITIES.values()),
            "timezone": "Africa/Algiers", "current": FIELDS, "hourly": FIELDS,
            "past_hours": 24, "forecast_hours": 0})
        r.raise_for_status()
        data = r.json()
        break
    except requests.RequestException as e:
        print("Open-Meteo ne repond pas:", type(e).__name__, flush=True)
        time.sleep(5)

rows = []
for city, d in zip(CITIES, data):
    for block in (d["hourly"], {k: [v] for k, v in d["current"].items()}):
        rows += [(city, *x) for x in zip(block["time"], *(block[f] for f in FIELDS.split(",")))]

conn = psycopg2.connect(os.environ["DATABASE_URL"], connect_timeout=15)
with conn, conn.cursor() as cur:
    cur.execute("""CREATE TABLE IF NOT EXISTS raw_weather (
        city text, observed_at timestamp, temperature real,
        humidity real, wind real, code int, UNIQUE (city, observed_at))""")
    if rows:
        execute_values(cur, "INSERT INTO raw_weather VALUES %s ON CONFLICT DO NOTHING", rows)
    out = {}
    for city, (lat, lon) in CITIES.items():
        cur.execute("""SELECT observed_at, temperature, humidity, wind, code FROM raw_weather
            WHERE city=%s AND observed_at > (SELECT max(observed_at) FROM raw_weather WHERE city=%s)
            - interval '24 hours' ORDER BY observed_at""", (city, city))
        found = cur.fetchall()
        if not found:
            continue
        t, temp, hum, wind, code = found[-1]
        out[city] = {"lat": lat, "lon": lon, "at": t.isoformat(), "t": temp, "h": hum, "w": wind, "c": code,
                     "hist": [[x[0].isoformat(), x[1]] for x in found]}
        print(city, temp)
conn.close()
if not out:
    raise SystemExit("Aucune donnee disponible")
os.makedirs("site", exist_ok=True)
with open("site/data.json", "w", encoding="utf-8") as f:
    json.dump(out, f, ensure_ascii=False)
