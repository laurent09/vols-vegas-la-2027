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

from fast_flights import FlightQuery, Passengers, SearchSession, ShoppingOptions, create_query, get_flights
from fast_flights.fetcher import _build_default_client, _extract_wiz_global_value, fetch_flights_html
from fast_flights.shopping import fetch_shopping_results
from fast_flights.session import ShoppingContext

PARIS = os.environ.get("AEROPORT_PARIS", "CDG")
NB_OFFRES = int(os.environ.get("NB_OFFRES", "12"))
MAX_ESCALES = int(os.environ.get("MAX_ESCALES", "2"))  # 0 direct, 1 ou 2 escales
DETAILS_RETOUR = int(os.environ.get("GOOGLE_DETAILS_RETOUR", "3"))
GROUPE = min(9, int(os.environ.get("GROUPE_RECHERCHE", "9")))  # 9 = maximum de Google ; 1 = désactivé  # Google : 9 passagers maximum
appels = 0


def log(*a):
    print(*a, file=sys.stderr, flush=True)


def pause():
    time.sleep(random.uniform(6.0, 10.0))  # rester discret : Google répond 429 si on va trop vite


def requete(combo, adultes):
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
    return q


CACHE_CTX = os.path.join(os.environ.get("RUNNER_TEMP", "/tmp"), "google_flights_ctx.json")


def contexte_frais():
    """Identifiants de session Google (f.sid, bl) lus sur une vraie page de recherche.

    Sans eux, la bibliothèque utilise des valeurs figées de mars 2026 : testé en déc. 2026,
    les recherches multi-destinations étaient alors lentes (30 s) ou vides ; avec des
    valeurs fraîches elles répondent en moins de 3 s. Gardés 30 min entre deux combinaisons.
    """
    global appels
    try:
        with open(CACHE_CTX) as f:
            c = json.load(f)
        if time.time() - c["t"] < 1800:
            return c["f_sid"], c["bl"]
    except Exception:  # noqa: BLE001
        pass
    q = create_query(
        flights=[FlightQuery(date="2027-10-23", from_airport=PARIS, to_airport="LAS"),
                 FlightQuery(date="2027-10-25", from_airport="LAS", to_airport=PARIS)],
        trip="round-trip", seat="economy", passengers=Passengers(adults=1), language="fr", currency="EUR",
    )
    appels += 1
    html = fetch_flights_html(q)
    f_sid, bl = _extract_wiz_global_value(html, "FdrFJe"), _extract_wiz_global_value(html, "cfb2h")
    if f_sid and bl:
        with open(CACHE_CTX, "w") as f:
            json.dump({"t": time.time(), "f_sid": f_sid, "bl": bl}, f)
    else:
        log("  identifiants de session Google introuvables : valeurs par défaut")
    return f_sid, bl


def session(combo):
    # Testé sur GitHub Actions (déc. 2026) : SearchSession sans ShoppingOptions répond
    # pour l'aller-retour ET le multi-destinations. Le prix de la 1re étape est le prix
    # total du billet. Pour l'étape retour, la bibliothèque peut retomber sur des prix
    # « aller simple » : on ne garde donc un retour que s'il redonne le même prix total.
    q = requete(combo, 1)
    try:
        f_sid, bl = contexte_frais()
    except Exception as e:  # noqa: BLE001
        log(f"  identifiants de session indisponibles : {e}")
        f_sid = bl = None
    if not (f_sid and bl):
        return SearchSession(q)
    return SearchSession(q, shopping_context=ShoppingContext(f_sid=f_sid, bl=bl, referer=q.url()))


def filtrer(res):
    return [f for f in res if f.flights and len(f.flights) - 1 <= MAX_ESCALES and isinstance(f.price, (int, float)) and f.price > 0]


def resultats(s, essais=3):
    global appels
    for essai in range(essais):
        appels += 1
        pause()
        try:
            return filtrer(s.results())
        except Exception as e:  # noqa: BLE001
            if essai == essais - 1:
                raise
            attente = 60 if "429" in str(e) else 15
            log(f"  nouvel essai dans {attente} s après : {str(e)[:120]}")
            time.sleep(attente)


def iso(dt):
    # Google omet les zéros : [10] = 10h00, [None, 31] = 00h31
    a, m, j = (list(dt.date or []) + [None, None, None])[:3]
    h, mi = (list(dt.time or []) + [None, None])[:2]
    a, m, j, h, mi = a or 0, m or 0, j or 0, h or 0, mi or 0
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
            "avion": s.plane_type or None,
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
        "co2_kg": round(f.carbon.emission / 1000) if getattr(f, "carbon", None) and f.carbon.emission else None,
        "escales": escales,
    }


def signature(f):
    return "|".join(f"{s.airline_code}{s.flight_number}{iso(s.departure)}" for s in f.flights)


def main():
    global appels
    combo = json.loads(sys.argv[1])
    s1 = session(combo)
    allers = sorted(resultats(s1), key=lambda f: f.price)
    lien_recherche = s1.current_search_url()
    if not allers:
        # Une réponse vide de Google est souvent un échec silencieux (délai dépassé) :
        # on ne conclut pas « pas de vol » sans un deuxième avis.
        time.sleep(15)
        allers = sorted(resultats(session(combo)), key=lambda f: f.price)
    if not allers:
        raise RuntimeError("réponse vide de Google (aucun vol ou recherche échouée)")

    # Dédoublonnage (mêmes vols), puis une sélection VARIÉE : les moins chers, mais aussi
    # le meilleur direct, le plus rapide et le meilleur de chaque nombre d'escales.
    vus, uniques = set(), []
    for f in allers:
        if signature(f) not in vus:
            vus.add(signature(f))
            uniques.append(f)
    def duree_tot(f):
        t = trajet(f)
        return t["duree_min"] or 10**6
    choisis = []
    for n in range(MAX_ESCALES + 1):  # meilleur prix par nombre d'escales
        meilleur = next((f for f in uniques if len(f.flights) - 1 == n), None)
        if meilleur:
            choisis.append(meilleur)
    choisis.append(min(uniques, key=duree_tot))  # le plus rapide
    for f in uniques:  # puis compléter par prix croissant
        choisis.append(f)
    top, vus = [], set()
    for f in choisis:
        if signature(f) not in vus:
            vus.add(signature(f))
            top.append(f)
    top = sorted(top[:NB_OFFRES], key=lambda f: f.price)
    # Horaires du retour : les moins chers + le meilleur direct + le plus rapide
    a_detailler = {signature(f) for f in top[:DETAILS_RETOUR]}
    direct = next((f for f in top if len(f.flights) == 1), None)
    if direct:
        a_detailler.add(signature(direct))
    a_detailler.add(signature(min(top, key=duree_tot)))

    offres = []
    for i, f in enumerate(top):
        retour, lien, cie_retour = None, None, []
        if signature(f) in a_detailler and f.select_token:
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
        # Testé sur GitHub Actions (déc. 2026) : avec les identifiants de session frais,
        # Google renvoie bien le total pour N passagers (ex. 816 € seul, 891 €/pers. à 9).
        g = []
        for essai in range(3):
            try:
                appels += 1
                pause()
                f_sid, bl = contexte_frais()
                _, _, _, res = fetch_shopping_results(
                    client=_build_default_client(proxy=None),
                    legs=requete(combo, GROUPE)._flights, tokens=[],
                    shopping=ShoppingOptions(ranking_mode="cheapest", result_sort="price"),
                    language="fr", currency="EUR", seat="economy",
                    passenger_counts=(GROUPE, 0, 0, 0), f_sid=f_sid, bl=bl,
                )
                g = filtrer(res)
                if g:
                    break
            except Exception as e:  # noqa: BLE001
                log(f"  recherche groupe, essai {essai + 1} : {str(e)[:120]}")
                time.sleep(15)
        try:
            # Google renvoie le TOTAL pour tous les passagers. Si le prix ressemble à celui
            # d'une seule personne, c'est que le nombre de passagers a été ignoré : on jette.
            ratio = (min(x.price for x in g) / top[0].price) if g else 0
            if g and ratio < GROUPE * 0.8:
                log(f"  prix groupe ignoré (rapport {ratio:.1f}, nombre de passagers non pris en compte)")
                g = []
            if g:
                par_sig = {}
                for x in g:
                    pp = round(x.price / GROUPE)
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
