"""Universal AI Guide: travel plans, transport search, learning and weather."""
import datetime as dt
import os
from urllib.parse import urlencode
from pathlib import Path

import requests
import streamlit as st
from dotenv import load_dotenv

load_dotenv(Path(__file__).with_name(".env"), override=True)
st.set_page_config(page_title="Universal AI Guide", page_icon="🌍", layout="wide")


def env(name, default=""):
    return os.getenv(name, default).strip()


def ask_ai(prompt):
    """Return the model's answer, or None after showing an error."""
    key = env("OPENROUTER_API_KEY")
    if not key:
        st.error("OPENROUTER_API_KEY is missing in .env")
        return None
    try:
        r = requests.post(
            "https://openrouter.ai/api/v1/chat/completions",
            headers={"Authorization": f"Bearer {key}"},
            json={
                "model": env("OPENROUTER_MODEL") or "openai/gpt-4o-mini",
                "messages": [{"role": "user", "content": prompt}],
                "max_tokens": 2500,
            },
            timeout=90,
        )
        if not r.ok:
            st.error(f"OpenRouter error {r.status_code}. Check your key and credits.")
            return None
        return r.json()["choices"][0]["message"]["content"]
    except (requests.RequestException, KeyError, ValueError):
        st.error("Could not reach the AI service. Please try again.")
        return None


@st.cache_data(ttl=3600, show_spinner=False)
def serp_request(params):
    # The key is added here so it never appears in an error message.
    r = requests.get(
        "https://serpapi.com/search.json",
        params={**params, "api_key": env("SERPAPI_KEY")},
        timeout=60,
    )
    data = r.json()
    # Raising keeps failed searches out of the cache.
    if "error" in data:
        raise RuntimeError(data["error"])
    return data


def serp(**params):
    if not env("SERPAPI_KEY"):
        st.error("SERPAPI_KEY is missing in .env")
        return {}
    try:
        return serp_request(params)
    except RuntimeError as exc:
        if "returned any results" in str(exc):
            return {"no_results": True}
        st.warning(str(exc))
    except (requests.RequestException, ValueError):
        st.error("Search failed. Check your internet connection.")
    return {}


# ---------- Sidebar ----------
with st.sidebar:
    st.header("Your trip")
    origin = st.text_input("From city", "Kolkata")
    destination = st.text_input("To city", "Bhubaneswar")
    travel_date = st.date_input(
        "Travel date",
        dt.date.today() + dt.timedelta(days=30),
        min_value=dt.date.today(),
    )
    travellers = st.number_input("Travellers", 1, 9, 1)
    days = st.slider("Trip duration (days)", 1, 30, 7)
    budget = st.selectbox("Budget style", ["Budget", "Standard", "Luxury"])
    interests = st.multiselect(
        "Interests",
        ["Culture", "Food", "Nature", "Adventure", "Shopping", "History"],
        ["Culture", "Food", "Nature"],
    )

st.title("🌍 Universal AI Guide")
st.caption("Learn any skill • Plan trips • Search transport")

(tab_plan, tab_flights, tab_trains, tab_buses, tab_hotels,
 tab_learn, tab_weather) = st.tabs(
    ["🗺️ Travel plan", "✈️ Flights", "🚆 Trains", "🚌 Buses", "🏨 Hotels",
     "📚 Learn & do", "⛅ Weather"]
)

# ---------- Travel plan ----------
with tab_plan:
    if st.button("✨ Generate travel plan"):
        with st.spinner("Writing your plan..."):
            plan = ask_ai(
                f"Create a {days}-day {budget.lower()} travel plan from {origin} to "
                f"{destination} for {travellers} traveller(s), starting {travel_date}. "
                f"Interests: {', '.join(interests) or 'general'}. "
                "Give a day-by-day plan and estimated costs in INR. "
                "Say clearly that prices are estimates."
            )
        if plan:
            st.session_state["plan"] = plan
    if "plan" in st.session_state:
        st.markdown(st.session_state["plan"])

# ---------- Transport search ----------
def find_airports(place):
    """Return up to three (code, name) airports that serve a city."""
    data = serp(engine="google_flights_autocomplete", q=place)
    for suggestion in data.get("suggestions", []):
        found = [
            (x["id"], x["name"])
            for x in suggestion.get("airports", [])
            if len(x.get("id", "")) == 3
        ]
        if found:
            return found[:3]
    return []


def vehicle_types(route):
    """Read bus or train from the icon of each part of a route."""
    icons = " ".join(
        t.get("icon", "").rsplit("/", 1)[-1].lower() for t in route.get("trips", [])
    )
    kinds = set()
    if "bus" in icons:
        kinds.add("bus")
    if "rail" in icons or "train" in icons:
        kinds.add("train")
    return kinds


with tab_flights:
    st.write(f"**{origin} → {destination}** on {travel_date}")
    st.caption("If your city has no airport, enter a nearby city for flights only.")
    left, right = st.columns(2)
    air_from = left.text_input("Flight from (optional)", "").strip() or origin
    air_to = right.text_input("Flight to (optional)", "").strip() or destination

    if st.button("🔎 Search flights"):
        with st.spinner("Searching flights..."):
            start, end = find_airports(air_from), find_airports(air_to)
        if not start or not end:
            missing = air_from if not start else air_to
            st.error(f"No flights available: no airport found for {missing}. "
                     "Enter a nearby city above.")
        else:
            st.caption(
                "Airports: " + ", ".join(n for _, n in start)
                + " → " + ", ".join(n for _, n in end)
            )
            with st.spinner("Searching flights..."):
                data = serp(
                    engine="google_flights",
                    departure_id=",".join(c for c, _ in start),
                    arrival_id=",".join(c for c, _ in end),
                    outbound_date=str(travel_date),
                    adults=int(travellers),
                    type=2,
                    currency="INR",
                )
            flights = data.get("best_flights", []) + data.get("other_flights", [])
            for option in flights[:5]:
                legs = option["flights"]
                airlines = ", ".join(dict.fromkeys(x["airline"] for x in legs))
                first = legs[0]["departure_airport"]
                st.write(
                    f"**{airlines}** | {first.get('id', '')} {first.get('time', '')} | "
                    f"{option.get('total_duration', '?')} min | "
                    f"{len(legs) - 1} stop(s) | ₹{option.get('price', 'n/a')}"
                )
            if data and not flights:
                st.error(f"No flights available from {air_from} to {air_to} on {travel_date}.")


# ---------- Trains and buses ----------
def transit_routes():
    """Return ({(names, duration): vehicle kinds}, whether a search worked)."""
    routes, worked = {}, False
    for mode in ("train", "bus"):
        data = serp(
            engine="google_maps_directions",
            start_addr=origin,
            end_addr=destination,
            travel_mode=3,
            prefer=mode,
        )
        worked = worked or bool(data)
        for route in data.get("directions", []):
            names = " → ".join(
                t["title"] for t in route.get("trips", [])
                if t.get("title") and t.get("travel_mode") != "Walking"
            )
            if names:
                key = (names, route.get("formatted_duration", ""))
                operators = {
                    t["service_run_by"]["name"]: t["service_run_by"].get("link", "")
                    for t in route.get("trips", [])
                    if t.get("service_run_by", {}).get("name")
                }
                routes[key] = (vehicle_types(route), operators)
    return routes, worked


for tab, kind, icon in [(tab_trains, "train", "🚆"), (tab_buses, "bus", "🚌")]:
    with tab:
        st.write(f"**{origin} → {destination}**")
        plural = "trains" if kind == "train" else "buses"
        site, url = (
            ("IRCTC", "https://www.irctc.co.in")
            if kind == "train"
            else ("AbhiBus", "https://www.abhibus.com")
        )
        if kind == "bus":
            st.subheader("State buses: West Bengal and Odisha")
            st.caption(
                "Check routes, timings and fares on each "
                "booking site. Links found by web search, January 2027."
            )
            for label, link in [
                ("SBSTC (South Bengal)", "https://sbstconline.co.in"),
                ("NBSTC (North Bengal)", "https://nbstc.in"),
                ("WBTC (West Bengal)", "https://www.wbtconline.in"),
                ("OSRTC (Odisha)", "https://booking.osrtc.org"),
            ]:
                st.link_button(label, link)
        st.link_button(
            "Open this route in Google Maps (worldwide)",
            "https://www.google.com/maps/dir/?"
            + urlencode({"api": 1, "origin": origin,
                         "destination": destination, "travelmode": "transit"}),
        )
        st.link_button(f"India only: check {plural} on {site}", url)
        st.caption(f"Enter {origin}, {destination} and {travel_date} on {site}.")
        st.caption(f"The search below uses Google Maps data, not {site}.")
        if st.button(f"{icon} Search {plural}"):
            with st.spinner(f"Searching {plural}..."):
                routes, worked = transit_routes()
            matches = [(k, ops) for k, (kinds, ops) in routes.items() if kind in kinds]
            for (names, duration), operators in matches[:8]:
                st.write(f"**{duration}** | {names}")
                for name, link in operators.items():
                    st.markdown(f"Operator: [{name}]({link})" if link else f"Operator: {name}")
            if worked and not matches:
                st.error(
                    f"No {plural} available from {origin} to {destination} "
                    "in Google Maps data."
                )
        st.caption(
            "Timings may not match your travel date, and seats aren't shown. "
            "Local services may be missing, so confirm with the operator."
        )

# ---------- Hotels ----------
with tab_hotels:
    check_out = travel_date + dt.timedelta(days=int(days))
    st.write(f"**Stays in {destination}**: {travel_date} to {check_out}")
    if st.button("🏨 Search hotels"):
        with st.spinner("Searching hotels..."):
            data = serp(
                engine="google_hotels",
                q=f"hotels in {destination}",
                check_in_date=str(travel_date),
                check_out_date=str(check_out),
                adults=int(travellers),
                currency="INR",
            )
        hotels = data.get("properties", [])
        for hotel in hotels[:10]:
            price = hotel.get("rate_per_night", {}).get("lowest", "Price not listed")
            st.markdown(f"**{hotel.get('name', 'Unnamed')}**")
            st.write(
                f"{price} per night | Rating: {hotel.get('overall_rating', 'n/a')} "
                f"({hotel.get('reviews', 0)} reviews)"
            )
            if hotel.get("link"):
                st.link_button("View hotel", hotel["link"])
        if data and not hotels:
            st.error(f"No hotels available in {destination} for these dates.")

# ---------- Learn & do ----------
with tab_learn:
    topic = st.text_input("What do you want to learn or do?", "Learn Python")
    if st.button("📘 Create guide"):
        with st.spinner("Writing your guide..."):
            guide = ask_ai(
                f"Give a clear step-by-step guide for: {topic}. "
                "Include what is needed, the steps, tips and common mistakes."
            )
        if guide:
            st.session_state["guide"] = guide
    if "guide" in st.session_state:
        st.markdown(st.session_state["guide"])

# ---------- Weather ----------
with tab_weather:
    city = st.text_input("City", destination)
    if st.button("Get weather"):
        try:
            places = requests.get(
                "https://geocoding-api.open-meteo.com/v1/search",
                params={"name": city, "count": 1},
                timeout=20,
            ).json().get("results")
            if not places:
                st.warning("City not found.")
            else:
                forecast = requests.get(
                    "https://api.open-meteo.com/v1/forecast",
                    params={
                        "latitude": places[0]["latitude"],
                        "longitude": places[0]["longitude"],
                        "daily": "temperature_2m_max,temperature_2m_min,"
                                 "precipitation_probability_max",
                        "timezone": "auto",
                    },
                    timeout=20,
                ).json()["daily"]
                st.table(
                    {
                        "Date": forecast["time"],
                        "Max °C": forecast["temperature_2m_max"],
                        "Min °C": forecast["temperature_2m_min"],
                        "Rain %": forecast["precipitation_probability_max"],
                    }
                )
        except (requests.RequestException, KeyError, ValueError):
            st.error("Weather service is unavailable. Please try again.")
