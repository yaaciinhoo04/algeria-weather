import json, os
import psycopg2, requests
from requests.adapters import HTTPAdapter
from urllib3.util.retry import Retry

CITIES = {"Alger": (36.75, 3.06), "Oran": (35.70, -0.63), "Tlemcen": (34.88, -1.32),
          "Constantine": (36.37, 6.61), "Annaba": (36.90, 7.77), "Sétif": (36.19, 5.41),
          "Ghardaïa": (32.49, 3.67), "Ouargla": (31.95, 5.33), "Béchar": (31.62, -2.22),
          "Adrar": (27.87, -0.29), "Tamanrasset": (22.79, 5.53)}
FIELDS = "temperature_2m,relative_humidity_2m,wind_speed_10m,weather_code"
INSERT = "INSERT INTO raw_weather VALUES (%s,%s,%s,%s,%s,%s) ON CONFLICT DO NOTHING"

session = requests.Session()
session.mount("https://", HTTPAdapter(max_retries=Retry(
    total=5, backoff_factor=3, status_forcelist=[429, 500, 502, 503, 504])))
r = session.get("https://api.open-meteo.com/v1/forecast", timeout=60, params={
    "latitude": ",".join(str(a) for a, _ in CITIES.values()),
    "longitude": ",".join(str(b) for _, b in CITIES.values()),
    "timezone": "Africa/Algiers", "current": FIELDS, "hourly": FIELDS,
    "past_hours": 24, "forecast_hours": 0})
r.raise_for_status()

conn = psycopg2.connect(os.environ["DATABASE_URL"])
with conn, conn.cursor() as cur:
    cur.execute("""CREATE TABLE IF NOT EXISTS raw_weather (
        city text, observed_at timestamp, temperature real,
        humidity real, wind real, code int, UNIQUE (city, observed_at))""")
    out = {}
    for (city, (lat, lon)), d in zip(CITIES.items(), r.json()):
        h, c = d["hourly"], d["current"]
        for row in zip(h["time"], *(h[f] for f in FIELDS.split(","))):
            cur.execute(INSERT, (city, *row))
        cur.execute(INSERT, (city, c["time"], *(c[f] for f in FIELDS.split(","))))
        cur.execute("""SELECT observed_at, temperature, humidity, wind, code FROM raw_weather
            WHERE city=%s AND observed_at > (SELECT max(observed_at) FROM raw_weather WHERE city=%s)
            - interval '24 hours' ORDER BY observed_at""", (city, city))
        rows = cur.fetchall()
        t, temp, hum, wind, code = rows[-1]
        out[city] = {"lat": lat, "lon": lon, "at": t.isoformat(), "t": temp, "h": hum, "w": wind, "c": code,
                     "hist": [[x[0].isoformat(), x[1]] for x in rows]}
        print(city, temp)
conn.close()
os.makedirs("site", exist_ok=True)
with open("site/data.json", "w", encoding="utf-8") as f:
    json.dump(out, f, ensure_ascii=False)
