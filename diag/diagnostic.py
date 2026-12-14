import sys, time
sys.stderr = sys.stdout
from fast_flights import FlightQuery, Passengers, create_query, SearchSession
from fast_flights.fetcher import fetch_flights_html, _extract_wiz_global_value
from fast_flights.session import ShoppingContext

def q(trip, date2, dep2):
    return create_query(flights=[FlightQuery(date="2027-10-23", from_airport="CDG", to_airport="LAS", max_stops=1),
                                 FlightQuery(date=date2, from_airport=dep2, to_airport="CDG", max_stops=1)],
                        trip=trip, seat="economy", passengers=Passengers(adults=1), language="fr", currency="EUR")

def show(nom, fn):
    print(f"\n===== {nom}", flush=True)
    try:
        r = fn()
        print("nb:", len(r), getattr(r, "diagnostics", None))
        for f in sorted(r, key=lambda f: f.price)[:3]:
            print("  ", f.price, f.airlines, [(s.from_airport.code, s.to_airport.code) for s in f.flights])
        return r
    except Exception as e:
        print("ERREUR", type(e).__name__, str(e)[:200])

rt = q("round-trip", "2027-10-25", "LAS")
html = fetch_flights_html(rt)
fsid, bl = _extract_wiz_global_value(html, "FdrFJe"), _extract_wiz_global_value(html, "cfb2h")
print("f_sid:", fsid, "bl:", bl)
mc = q("multi-city", "2027-11-02", "LAX")
ctx = ShoppingContext(f_sid=fsid, bl=bl, referer=mc.url())
for d in ["2027-11-02", "2027-11-04", "2027-11-06"]:
    m = q("multi-city", d, "LAX")
    time.sleep(8)
    show(f"défaut {d}", lambda: SearchSession(m).results())
    time.sleep(8)
    s = SearchSession(m, shopping_context=ShoppingContext(f_sid=fsid, bl=bl, referer=m.url()))
    r = show(f"frais {d}", lambda: s.results())
    if r:
        time.sleep(8)
        b = sorted(r, key=lambda f: f.price)[0]
        show(f"frais {d} retour", lambda: s.select(b).results())
