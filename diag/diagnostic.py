import sys, traceback
sys.stderr = sys.stdout
from fast_flights import FlightQuery, Passengers, create_query, get_flights, ShoppingOptions, SearchSession
from fast_flights.fetcher import fetch_flights_html
from fast_flights.parser import parse

def q(trip, date1="2027-10-23", date2="2027-10-25", dep2="LAS", adults=1, lang="fr", cur="EUR"):
    return create_query(flights=[FlightQuery(date=date1, from_airport="CDG", to_airport="LAS", max_stops=1),
                                 FlightQuery(date=date2, from_airport=dep2, to_airport="CDG", max_stops=1)],
                        trip=trip, seat="economy", passengers=Passengers(adults=adults), language=lang, currency=cur)
MC = dict(date2="2027-11-02", dep2="LAX")

def show(nom, fn):
    print(f"\n===== {nom}", flush=True)
    try:
        r = fn()
        print("nb résultats:", len(r), "diag:", getattr(r, "diagnostics", None))
        for f in sorted(r, key=lambda f: f.price)[:4]:
            print("  ", f.price, f.airlines, [(s.from_airport.code, s.to_airport.code, s.departure.date, s.departure.time) for s in f.flights], "token:", bool(f.select_token))
        return r
    except Exception as e:
        print("ERREUR", type(e).__name__, str(e)[:300])

show("A. multi-city HTML direct", lambda: parse(fetch_flights_html(q("multi-city", **MC))))
show("B. multi-city RPC (2e essai)", lambda: get_flights(q("multi-city", **MC)))
sA = SearchSession(q("multi-city", **MC))
o = show("C. multi-city SearchSession", lambda: sA.results())
if o:
    best = sorted(o, key=lambda f: f.price)[0]
    show("C2. multi-city retour LAX via select", lambda: sA.select(best).results())
show("D1. 9 adultes RPC shopping", lambda: get_flights(q("round-trip", adults=9), shopping=ShoppingOptions(ranking_mode="cheapest", result_sort="price")))
show("D2. 9 adultes SearchSession", lambda: SearchSession(q("round-trip", adults=9)).results())
show("D3. 2 adultes HTML", lambda: get_flights(q("round-trip", adults=2)))
show("D4. 5 adultes HTML", lambda: get_flights(q("round-trip", adults=5)))
show("D5. 1 adulte HTML (témoin)", lambda: get_flights(q("round-trip", adults=1)))
show("E. multi-city HTML 9 adultes", lambda: parse(fetch_flights_html(q("multi-city", adults=9, **MC))))
