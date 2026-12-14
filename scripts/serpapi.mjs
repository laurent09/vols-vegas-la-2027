// Source : SerpApi, moteur « google_flights » (résultats Google Flights en JSON).
// Doc : https://serpapi.com/google-flights-api
//
// Google Flights renvoie d'abord les vols ALLER, chacun avec le prix TOTAL du billet
// (aller + retour sur un même billet, retour le moins cher). Les horaires du retour
// demandent un appel de plus par offre (departure_token) : on le fait pour les
// SERPAPI_DETAILS_RETOUR premières offres (1 par défaut, pour limiter le quota).

import { DEPART, MAX_ESCALES, NB_OFFRES } from './config.mjs';

const ENDPOINT = 'https://serpapi.com/search.json';

async function appel(params, apiKey) {
  const url = new URL(ENDPOINT);
  for (const [k, v] of Object.entries({ ...params, api_key: apiKey })) url.searchParams.set(k, String(v));
  let derniereErreur;
  for (let essai = 1; essai <= 3; essai++) {
    try {
      const res = await fetch(url, { signal: AbortSignal.timeout(90_000) });
      const json = await res.json().catch(() => ({}));
      if (json.error) {
        // « Google Flights hasn't returned any results » = pas de vol, pas une panne.
        if (/no results|hasn't returned any results/i.test(json.error)) return { vide: true, json };
        const err = new Error(`SerpApi : ${json.error}`);
        if (res.status === 401 || res.status === 403 || /api key|plan|searches/i.test(json.error)) err.fatal = true;
        throw err;
      }
      if (!res.ok) throw new Error(`SerpApi HTTP ${res.status}`);
      return { vide: false, json };
    } catch (e) {
      derniereErreur = e;
      if (e.fatal) throw e;
      await new Promise((r) => setTimeout(r, 3000 * essai));
    }
  }
  throw derniereErreur;
}

function versTrajet(option) {
  const vols = (option.flights || []).map((f) => ({
    compagnie: f.airline,
    numero: f.flight_number,
    de: f.departure_airport?.id,
    vers: f.arrival_airport?.id,
    depart: (f.departure_airport?.time || '').replace(' ', 'T'),
    arrivee: (f.arrival_airport?.time || '').replace(' ', 'T'),
    duree_min: f.duration,
  }));
  if (!vols.length) return null;
  return {
    de: vols[0].de,
    vers: vols.at(-1).vers,
    depart: vols[0].depart,
    arrivee: vols.at(-1).arrivee,
    duree_min: option.total_duration ?? null,
    vols,
    escales: (option.layovers || []).map((l) => ({ code: l.id, nom: l.name, duree_min: l.duration })),
  };
}

const options = (json) =>
  [...(json.best_flights || []), ...(json.other_flights || [])].filter(
    (o) => typeof o.price === 'number' && (o.layovers || []).length <= MAX_ESCALES
  );

export async function rechercher(combo, { apiKey }) {
  const paris = DEPART.codes.join(',');
  const base = {
    engine: 'google_flights',
    hl: 'fr',
    gl: 'fr',
    currency: 'EUR',
    adults: 1,
    travel_class: 1, // économique
    stops: MAX_ESCALES + 1, // 2 = « 1 escale ou moins »
  };
  const params =
    combo.type === 'vegas'
      ? { ...base, type: 1, departure_id: paris, arrival_id: 'LAS', outbound_date: combo.aller, return_date: combo.retour_date }
      : {
          ...base,
          type: 3,
          multi_city_json: JSON.stringify([
            { departure_id: paris, arrival_id: 'LAS', date: combo.aller },
            { departure_id: 'LAX', arrival_id: paris, date: combo.retour_date },
          ]),
        };

  const { vide, json } = await appel(params, apiKey);
  const lienRecherche = json.search_metadata?.google_flights_url || null;
  let appels = 1;
  if (vide) return { offres: [], appels, lienRecherche };

  const top = options(json)
    .sort((a, b) => a.price - b.price)
    .slice(0, NB_OFFRES);

  const nbDetails = Number(process.env.SERPAPI_DETAILS_RETOUR ?? 1);
  const offres = [];
  for (const [i, o] of top.entries()) {
    let prix = o.price;
    let retour = null;
    if (i < nbDetails && o.departure_token) {
      try {
        const r = await appel({ ...params, departure_token: o.departure_token }, apiKey);
        appels++;
        const retours = r.vide ? [] : options(r.json).sort((a, b) => a.price - b.price);
        if (retours.length) {
          retour = versTrajet(retours[0]);
          prix = retours[0].price; // prix réel du billet complet choisi
        }
      } catch (e) {
        if (e.fatal) throw e;
        console.warn(`  détails retour indisponibles : ${e.message}`);
      }
    }
    const aller = versTrajet(o);
    if (!aller) continue;
    const compagnies = [...new Set([...aller.vols, ...(retour?.vols || [])].map((v) => v.compagnie).filter(Boolean))];
    offres.push({
      prix: Math.round(prix),
      devise: 'EUR',
      compagnies,
      aller,
      retour, // null = horaires du retour non récupérés (le prix inclut bien le retour)
      lien: lienRecherche,
    });
  }
  offres.sort((a, b) => a.prix - b.prix);
  return { offres, appels, lienRecherche };
}
