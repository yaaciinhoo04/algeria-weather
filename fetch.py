import getpass, os
import psycopg2, requests

CITIES = {"Tlemcen": (34.88, -1.32), "Alger": (36.75, 3.06),
          "Oran": (35.70, -0.63), "Constantine": (36.37, 6.61),
          "Ouargla": (31.95, 5.33)}

conn = psycopg2.connect(host="localhost", dbname="weather", user="postgres",
    password=os.getenv("PGPASSWORD") or getpass.getpass("Mot de passe PostgreSQL : "))

with conn, conn.cursor() as cur:
    cur.execute("""CREATE TABLE IF NOT EXISTS raw_weather (
        city text, observed_at timestamp, temperature real,
        humidity real, wind real, code int,
        UNIQUE (city, observed_at))""")
    for city, (lat, lon) in CITIES.items():
        r = requests.get("https://api.open-meteo.com/v1/forecast", timeout=30, params={
            "latitude": lat, "longitude": lon, "timezone": "Africa/Algiers",
            "current": "temperature_2m,relative_humidity_2m,wind_speed_10m,weather_code"})
        r.raise_for_status()
        c = r.json()["current"]
        cur.execute("INSERT INTO raw_weather VALUES (%s,%s,%s,%s,%s,%s) ON CONFLICT DO NOTHING",
            (city, c["time"], c["temperature_2m"], c["relative_humidity_2m"],
             c["wind_speed_10m"], c["weather_code"]))
        print(city, c["temperature_2m"], "°C")
conn.close()