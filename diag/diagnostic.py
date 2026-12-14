import traceback, json
from fast_flights import FlightQuery, Passengers, create_query, get_flights, ShoppingOptions, SearchSession, select_flight, get_return_flights
from fast_flights.fetcher import fetch_flights_html

def q(trip, date1="2027-10-23", date2="2027-10-25", dep2="LAS", adults=1, lang="fr", cur="EUR"):
    return create_query(flights=[FlightQuery(date=date1, from_airport="CDG", to_airport="LAS", max_stops=1),
                                 FlightQuery(date=date2, from_airport=dep2, to_airport="CDG", max_stops=1)],
                        trip=trip, seat="economy", passengers=Passengers(adults=adults), language=lang, currency=cur)

def show(nom, fn):
    print(f"\n===== {nom}")
    try:
        r = fn()
        print("nb résultats:", len(r), "diag:", getattr(r, "diagnostics", None))
        for f in r[:4]:
            print("  ", f.price, f.airlines, [(s.from_airport.code, s.to_airport.code, s.departure.date, s.departure.time) for s in f.flights], "token:", bool(f.select_token))
        return r
    except Exception:
        traceback.print_exc()

# 1. HTML brut
print("===== HTML brut")
try:
    qq = q("round-trip")
    print("URL:", qq.url())
    html = fetch_flights_html(qq)
    print("taille:", len(html), "| consent:", "consent" in html[:5000].lower(), "| ds:1:", "ds:1" in html, "| captcha:", "captcha" in html.lower() or "unusual traffic" in html.lower())
    print(html[:600].replace("\n"," "))
except Exception:
    traceback.print_exc()

show("2. aller-retour HTML (sans shopping)", lambda: get_flights(q("round-trip")))
show("3. aller-retour HTML en-US/USD", lambda: get_flights(q("round-trip", lang="en-US", cur="USD")))
show("4. aller-retour date proche (2027-02-10)", lambda: get_flights(q("round-trip", "2027-02-10", "2027-02-17")))
show("5. aller-retour shopping RPC", lambda: get_flights(q("round-trip"), shopping=ShoppingOptions(ranking_mode="cheapest", result_sort="price")))
show("6. multi-city RPC", lambda: get_flights(q("multi-city", date2="2027-11-02", dep2="LAX")))
show("7. multi-city RPC en-US/USD", lambda: get_flights(q("multi-city", date2="2027-11-02", dep2="LAX", lang="en-US", cur="USD")))
r9 = show("8. aller-retour 9 adultes HTML", lambda: get_flights(q("round-trip", adults=9)))
r = show("9. SearchSession sans shopping", lambda: SearchSession(q("round-trip")).results())
if r:
    s = SearchSession(q("round-trip"))
    out = s.results()
    show("10. retour via SearchSession.select", lambda: s.select(out[0]).results())
    show("11. get_return_flights", lambda: get_return_flights(select_flight(q("round-trip"), out[0])))
