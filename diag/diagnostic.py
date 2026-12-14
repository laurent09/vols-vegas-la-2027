import sys, time
sys.stderr = sys.stdout
from fast_flights import FlightQuery, Passengers, create_query, ShoppingOptions
from fast_flights.fetcher import fetch_flights_html, _extract_wiz_global_value, _build_default_client
from fast_flights.shopping import fetch_shopping_results

html = fetch_flights_html(create_query(flights=[FlightQuery(date="2027-10-22", from_airport="CDG", to_airport="LAS"), FlightQuery(date="2027-10-25", from_airport="LAS", to_airport="CDG")], trip="round-trip", seat="economy", passengers=Passengers(adults=1), language="fr", currency="EUR"))
fsid, bl = _extract_wiz_global_value(html, "FdrFJe"), _extract_wiz_global_value(html, "cfb2h")
print("ctx", fsid, bl)

def cherche(nb, legs, label):
    for essai in range(3):
        try:
            client = _build_default_client(proxy=None)
            _, _, _, r = fetch_shopping_results(client=client, legs=legs, tokens=[], shopping=ShoppingOptions(ranking_mode="cheapest", result_sort="price"),
                language="fr", currency="EUR", seat="economy", passenger_counts=(nb, 0, 0, 0), f_sid=fsid, bl=bl)
            print(f"== {label} {nb} adultes : {len(r)} résultats", r.diagnostics)
            return {"|".join(s.airline_code + s.flight_number for s in f.flights): f.price for f in r}
        except Exception as e:
            print("erreur", essai, type(e).__name__, str(e)[:150]); time.sleep(10)
    return {}

L = lambda d1, o2, d2: [FlightQuery(date=d1, from_airport="CDG", to_airport="LAS", max_stops=2), FlightQuery(date=d2, from_airport=o2, to_airport="CDG", max_stops=2)]
for legs, label in [(L("2027-10-22", "LAX", "2027-11-03"), "LA 22/10-3/11"), (L("2027-10-23", "LAS", "2027-10-25"), "Vegas 23-25/10")]:
    res = {}
    for nb in (1, 2, 5, 9):
        res[nb] = cherche(nb, legs, label); time.sleep(8)
    print(f"--- {label}")
    for sig, p1 in sorted(res[1].items(), key=lambda x: x[1])[:8]:
        ligne = [f"1p={p1}"]
        for nb in (2, 5, 9):
            pn = res[nb].get(sig)
            ligne.append(f"{nb}p={pn} ({pn/nb:.0f}/pers)" if pn else f"{nb}p=—")
        print(sig, " | ".join(ligne))
