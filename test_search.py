import os, requests
from datetime import date, timedelta
from dotenv import load_dotenv

load_dotenv(override=True)

def serp(**params):
    params["api_key"] = os.getenv("SERPAPI_KEY")
    r = requests.get("https://serpapi.com/search.json",
                     params=params, timeout=60)
    data = r.json()
    if "error" in data:
        print("Error:", data["error"])
    return data

flights = serp(engine="google_flights", departure_id="CCU",
               arrival_id="DEL", type=2, currency="INR",
               outbound_date=str(date.today() + timedelta(days=30)))
for f in (flights.get("best_flights") or flights.get("other_flights", []))[:3]:
    print(f["flights"][0]["airline"], f.get("price"))

transit = serp(engine="google_maps_directions", start_addr="Kolkata",
               end_addr="Bhubaneswar", travel_mode=3)
for d in transit.get("directions", [])[:3]:
    print(d.get("travel_mode"), d.get("formatted_duration"))
    for t in d.get("trips", []):
        print("  ", t.get("travel_mode"), t.get("title"))