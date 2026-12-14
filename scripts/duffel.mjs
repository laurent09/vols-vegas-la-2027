// Source : Duffel API (offres réelles des compagnies, multi-destinations natif).
// Doc : https://duffel.com/docs/api/v2/offer-requests
// Un seul appel par recherche donne le billet complet (aller + retour) avec tous les horaires.
// ATTENTION : un jeton de test (duffel_test_…) renvoie des offres fictives → refusé ici.

import { DEPART, MAX_ESCALES, NB_OFFRES } from './config.mjs';

const ENDPOINT = 'https://api.duffel.com/air/offer_requests?return_offers=true&supplier_timeout=30000';

const tauxCache = {};
async function versEuros(montant, devise) {
  if (devise === 'EUR') return montant;
  if (!tauxCache[devise]) {
    // Taux de change officiels BCE via Frankfurter
    const res = await fetch(`https://api.frankfurter.app/latest?from=${devise}&to=EUR`);
    const j = await res.json();
    if (!j.rates?.EUR) throw new Error(`taux ${devise}→EUR introuvable`);
    tauxCache[devise] = j.rates.EUR;
  }
  return montant * tauxCache[devise];
}

function minutesISO(iso) {
  const m = /P(?:(\d+)D)?T?(?:(\d+)H)?(?:(\d+)M)?/.exec(iso || '');
  if (!m) return null;
  return (+m[1] || 0) * 1440 + (+m[2] || 0) * 60 + (+m[3] || 0);
}

const ecart = (a, b) => Math.round((new Date(b) - new Date(a)) / 60000); // même aéroport → même fuseau

function versTrajet(slice) {
  const segs = slice.segments || [];
  if (!segs.length) return null;
  const vols = segs.map((s) => ({
    compagnie: s.marketing_carrier?.name,
    numero: `${s.marketing_carrier?.iata_code || ''} ${s.marketing_carrier_flight_number || ''}`.trim(),
    opere_par: s.operating_carrier?.name !== s.marketing_carrier?.name ? s.operating_carrier?.name : undefined,
    de: s.origin?.iata_code,
    vers: s.destination?.iata_code,
    depart: s.departing_at?.slice(0, 16),
    arrivee: s.arriving_at?.slice(0, 16),
    duree_min: minutesISO(s.duration),
  }));
  const escales = segs.slice(1).map((s, i) => ({
    code: s.origin?.iata_code,
    nom: s.origin?.city_name || s.origin?.name,
    duree_min: ecart(segs[i].arriving_at, s.departing_at),
  }));
  let duree = minutesISO(slice.duration);
  if (duree == null && vols.every((v) => v.duree_min != null)) {
    duree = vols.reduce((t, v) => t + v.duree_min, 0) + escales.reduce((t, e) => t + e.duree_min, 0);
  }
  return {
    de: vols[0].de,
    vers: vols.at(-1).vers,
    depart: vols[0].depart,
    arrivee: vols.at(-1).arrivee,
    duree_min: duree,
    vols,
    escales,
  };
}

export async function rechercher(combo, { apiKey }) {
  if (apiKey.startsWith('duffel_test_')) {
    const e = new Error('Jeton Duffel de TEST : offres fictives, refusé. Utilisez un jeton « live ».');
    e.fatal = true;
    throw e;
  }
  const slices = [
    { origin: DEPART.codeVille, destination: 'LAS', departure_date: combo.aller },
    { origin: combo.retour_depuis, destination: DEPART.codeVille, departure_date: combo.retour_date },
  ];
  const body = {
    data: { slices, passengers: [{ type: 'adult' }], cabin_class: 'economy', max_connections: MAX_ESCALES },
  };
  let json;
  for (let essai = 1; essai <= 3; essai++) {
    const res = await fetch(ENDPOINT, {
      method: 'POST',
      headers: {
        Authorization: `Bearer ${apiKey}`,
        'Duffel-Version': 'v2',
        'Content-Type': 'application/json',
        Accept: 'application/json',
      },
      body: JSON.stringify(body),
      signal: AbortSignal.timeout(120_000),
    });
    json = await res.json().catch(() => ({}));
    if (res.ok) break;
    const msg = json.errors?.map((e) => e.message).join(' ; ') || `HTTP ${res.status}`;
    const err = new Error(`Duffel : ${msg}`);
    if (res.status === 401 || res.status === 403) err.fatal = true;
    if (err.fatal || essai === 3) throw err;
    await new Promise((r) => setTimeout(r, 3000 * essai));
  }

  const vus = new Map(); // dédoublonne les mêmes vols vendus avec plusieurs tarifs
  for (const o of json.data?.offers || []) {
    const [sa, sr] = o.slices || [];
    const aller = sa && versTrajet(sa);
    const retour = sr && versTrajet(sr);
    if (!aller || !retour) continue;
    if (aller.escales.length > MAX_ESCALES || retour.escales.length > MAX_ESCALES) continue;
    const prix = Math.round(await versEuros(Number(o.total_amount), o.total_currency));
    const cle = [...aller.vols, ...retour.vols].map((v) => v.numero + v.depart).join('|');
    if (vus.has(cle) && vus.get(cle).prix <= prix) continue;
    vus.set(cle, {
      prix,
      devise: 'EUR',
      prix_origine: o.total_currency !== 'EUR' ? `${o.total_amount} ${o.total_currency}` : undefined,
      compagnies: [...new Set([o.owner?.name, ...aller.vols.map((v) => v.compagnie), ...retour.vols.map((v) => v.compagnie)].filter(Boolean))],
      aller,
      retour,
      lien: null, // Duffel ne fournit pas de page publique : la page propose la vérification Google Flights
    });
  }
  const offres = [...vus.values()].sort((a, b) => a.prix - b.prix).slice(0, NB_OFFRES);
  return { offres, appels: 1, lienRecherche: null };
}
