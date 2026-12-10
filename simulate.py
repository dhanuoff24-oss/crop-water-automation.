"""Fake sensor sender to test the dashboard without hardware."""
import json, random, time, urllib.request

URL = "http://localhost:5000/api/data"
while True:
    payload = {
        "tank_distance_cm": round(random.uniform(0, 20), 1),
        "plant_distance_cm": round(random.uniform(40, 90), 1),
        "rain": int(random.random() < 0.25),
        "soil_percent": random.randint(10, 90),
        "temperature": random.randint(24, 38),
        "humidity": random.randint(40, 85),
        "ldr_percent": random.randint(5, 100),
    }
    req = urllib.request.Request(URL, json.dumps(payload).encode(), {"Content-Type": "application/json"})
    print(payload, "->", urllib.request.urlopen(req).read().decode().strip())
    time.sleep(3)
