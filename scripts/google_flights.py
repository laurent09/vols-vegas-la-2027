"""Source GRATUITE : lit Google Flights directement (bibliothèque faster-flights).

Appelé par maj-prix.mjs pour une combinaison de dates :
    python3 scripts/google_flights.py '{"aller":"2027-10-23","retour_depuis":"LAS","retour_date":"2027-10-25","type":"vegas"}'
Écrit sur la sortie standard un JSON {offres, appels, lienRecherche, groupe}.

Règles :
- le prix est toujours celui d'UN billet complet (aller + retour ou multi-destinations),
  pris dans la liste des allers où Google affiche le prix total du voyage ;
- les horaires du retour ne sont gardés que si Google confirme le même prix total ;
- en cas de doute ou de blocage : erreur, jamais de prix approximatif.
"""

import json
import os
import random
import sys
import time

from fast_flights import FlightQuery, Passengers, SearchSession, ShoppingOptions, create_query

PARIS = os.environ.get("AEROPORT_PARIS", "CDG")
NB_OFFRES = 5
MAX_ESCALES = 1
DETAILS_RETOUR = int(os.environ.get("GOOGLE_DETAILS_RETOUR", "3"))
GROUPE = min(9, int(os.environ.get("GROUPE_RECHERCHE", "9")))  # Google : 9 passagers maximum
appels = 0


def log(*a):
    print(*a, file=sys.stderr, flush=True)


def pause():
    time.sleep(random.uniform(2.0, 4.5))  # rester discret


def session(combo, adultes):
    legs = [
        FlightQuery(date=combo["aller"], from_airport=PARIS, to_airport="LAS", max_stops=MAX_ESCALES),
        FlightQuery(date=combo["retour_date"], from_airport=combo["retour_depuis"], to_airport=PARIS, max_stops=MAX_ESCALES),
    ]
    q = create_query(
        flights=legs,
        trip="round-trip" if combo["type"] == "vegas" else "multi-city",
        seat="economy",
        passengers=Passengers(adults=adultes),
        language="fr",
        currency="EUR",
    )
    # Avec ShoppingOptions, la bibliothèque lève une erreur au lieu de retomber
    # sur des prix « aller simple » : c'est voulu.
    return SearchSession(q, shopping=ShoppingOptions(ranking_mode="cheapest", result_sort="price"))


def resultats(s):
    global appels
    appels += 1
    pause()
    res = s.results()
    return [f for f in res if f.flights and len(f.flights) - 1 <= MAX_ESCALES and isinstance(f.price, (int, float)) and f.price > 0]


def iso(dt):
    (a, m, j), (h, mi) = dt.date, dt.time
    return f"{a:04d}-{m:02d}-{j:02d}T{h:02d}:{mi:02d}"


def minutes_entre(a, b):
    from datetime import datetime

    return round((datetime.fromisoformat(b) - datetime.fromisoformat(a)).total_seconds() / 60)


def trajet(f):
    vols = [
        {
            "compagnie": None,
            "numero": f"{s.airline_code} {s.flight_number}".strip() or None,
            "de": s.from_airport.code,
            "vers": s.to_airport.code,
            "depart": iso(s.departure),
            "arrivee": iso(s.arrival),
            "duree_min": s.duration,
        }
        for s in f.flights
    ]
    escales = []
    for prec, s in zip(f.flights, f.flights[1:]):
        escales.append({
            "code": s.from_airport.code,
            "nom": s.from_airport.name,
            "duree_min": minutes_entre(iso(prec.arrival), iso(s.departure)),
        })
    duree = sum(v["duree_min"] or 0 for v in vols) + sum(e["duree_min"] for e in escales)
    return {
        "de": vols[0]["de"],
        "vers": vols[-1]["vers"],
        "depart": vols[0]["depart"],
        "arrivee": vols[-1]["arrivee"],
        "duree_min": duree,
        "vols": vols,
        "escales": escales,
    }


def signature(f):
    return "|".join(f"{s.airline_code}{s.flight_number}{iso(s.departure)}" for s in f.flights)


def main():
    combo = json.loads(sys.argv[1])
    s1 = session(combo, 1)
    allers = sorted(resultats(s1), key=lambda f: f.price)
    lien_recherche = s1.current_search_url()
    if not allers:
        print(json.dumps({"offres": [], "appels": appels, "lienRecherche": lien_recherche}))
        return

    # Dédoublonnage (même vols) puis top 5
    vus, top = set(), []
    for f in allers:
        if signature(f) in vus:
            continue
        vus.add(signature(f))
        top.append(f)
        if len(top) == NB_OFFRES:
            break

    offres = []
    for i, f in enumerate(top):
        retour, lien, cie_retour = None, None, []
        if i < DETAILS_RETOUR and f.select_token:
            try:
                s2 = s1.select(f)
                retours = sorted(resultats(s2), key=lambda r: r.price)
                # On garde le retour seulement si Google redonne le même prix total.
                r = next((r for r in retours if abs(r.price - f.price) <= 2), None)
                if r:
                    retour = trajet(r)
                    cie_retour = r.airlines or []
                    s3 = s2.select(r)
                    lien = s3.booking_url()
                elif retours:
                    log(f"  retour : prix différent ({retours[0].price} vs {f.price}), horaires ignorés")
            except Exception as e:  # noqa: BLE001
                log(f"  détails retour indisponibles : {e}")
        offres.append({
            "prix": round(f.price),
            "devise": "EUR",
            "compagnies": list(dict.fromkeys([*(f.airlines or []), *cie_retour])),
            "aller": trajet(f),
            "retour": retour,
            "lien": lien or lien_recherche,
            "_sig": signature(f),
        })

    # Prix pour le groupe : même recherche avec GROUPE passagers
    groupe = None
    if GROUPE > 1:
        try:
            g = resultats(session(combo, GROUPE))
            if g:
                # Google affiche normalement le total pour tous les passagers ;
                # on le vérifie en comparant avec le prix pour 1 personne.
                ratio = min(x.price for x in g) / top[0].price
                total = ratio > GROUPE / 3
                par_sig = {}
                for x in g:
                    pp = round(x.price / GROUPE) if total else round(x.price)
                    par_sig[signature(x)] = min(pp, par_sig.get(signature(x), 10**9))
                for o in offres:
                    if o["_sig"] in par_sig:
                        o["prix_groupe"] = par_sig[o["_sig"]]
                groupe = {"places": GROUPE, "min": min(par_sig.values())}
        except Exception as e:  # noqa: BLE001
            log(f"  recherche groupe indisponible : {e}")

    for o in offres:
        del o["_sig"]
    print(json.dumps({"offres": offres, "appels": appels, "lienRecherche": lien_recherche, "groupe": groupe}, ensure_ascii=False))


if __name__ == "__main__":
    try:
        main()
    except Exception as e:  # noqa: BLE001
        print(json.dumps({"erreur": f"{type(e).__name__}: {e}"[:400], "appels": appels}))
        sys.exit(2)
