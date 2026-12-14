// Met à jour data/prix.json et data/historique.json, puis envoie les alertes.
// Usage : SERPAPI_KEY=… node scripts/maj-prix.mjs    (ou DUFFEL_TOKEN=…)

import { readFile, writeFile, mkdir } from 'node:fs/promises';
import path from 'node:path';
import { pathToFileURL, fileURLToPath } from 'node:url';
import { combinaisons, SEUILS } from './config.mjs';

const RACINE = path.resolve(path.dirname(fileURLToPath(import.meta.url)), '..');
const DATA = process.env.DATA_DIR || path.join(RACINE, 'data');

async function lireJSON(fichier, defaut) {
  try {
    return JSON.parse(await readFile(fichier, 'utf8'));
  } catch {
    return defaut;
  }
}

function jourParis(d = new Date()) {
  return new Intl.DateTimeFormat('fr-CA', { timeZone: 'Europe/Paris' }).format(d); // AAAA-MM-JJ
}

const fmtDate = (iso) =>
  new Date(iso + 'T12:00:00Z').toLocaleDateString('fr-FR', { weekday: 'short', day: 'numeric', month: 'short', timeZone: 'UTC' });

export function libelle(c) {
  const ville = c.retour_depuis === 'LAS' ? 'Las Vegas' : 'Los Angeles';
  return `Aller ${fmtDate(c.aller)} · retour ${fmtDate(c.retour_date)} depuis ${ville}`;
}

// Ordre des sources : Google Flights direct (gratuit), puis les API en secours si une clé existe.
async function choisirSources() {
  const sources = [];
  if (process.env.DESACTIVER_GOOGLE !== '1') {
    sources.push({ nom: 'google', ...(await import('./google.mjs')) });
  }
  if (process.env.SERPAPI_KEY) {
    sources.push({ nom: 'serpapi', apiKey: process.env.SERPAPI_KEY, ...(await import('./serpapi.mjs')) });
  }
  if (process.env.DUFFEL_TOKEN) {
    sources.push({ nom: 'duffel', apiKey: process.env.DUFFEL_TOKEN, ...(await import('./duffel.mjs')) });
  }
  if (!sources.length) throw new Error('Aucune source : réactiver Google ou définir SERPAPI_KEY / DUFFEL_TOKEN.');
  return sources;
}

// Essaie chaque source jusqu'à obtenir des offres. Un résultat vide n'est retenu
// que si aucune source de secours n'a trouvé mieux.
async function rechercherAvecSecours(sources, combo) {
  let vide = null;
  let derniereErreur = null;
  let appels = 0;
  for (const src of sources) {
    if (src.horsService) continue;
    try {
      const r = await src.rechercher(combo, { apiKey: src.apiKey });
      appels += r.appels || 0;
      if (r.offres.length) return { ...r, appels, source: src.nom };
      vide ||= { ...r, source: src.nom };
    } catch (e) {
      console.log(`\n  ${src.nom} : ${e.message}`);
      derniereErreur = e;
      if (e.fatal) src.horsService = true; // clé invalide, quota épuisé… : on n'insiste pas
    }
  }
  if (vide) return { ...vide, appels };
  throw derniereErreur || new Error('aucune source disponible');
}

export function calculerAlertes(ancien, nouveau) {
  const alertes = [];
  for (const [id, c] of Object.entries(nouveau.combinaisons)) {
    if (c.statut !== 'ok' || c.min == null) continue;
    const prec = ancien?.combinaisons?.[id];
    const avant = prec?.statut === 'ok' || prec?.statut === 'ancien' ? prec.min : null;
    const seuil = SEUILS[c.type];
    const raisons = [];
    if (avant != null && c.min < avant - 1) raisons.push(`baisse de ${avant - c.min} € (avant : ${avant} €)`);
    if (c.min < seuil && (avant == null || avant >= seuil)) raisons.push(`passe sous ${seuil} €`);
    if (raisons.length) {
      alertes.push({ id, prix: c.min, avant, seuil, raisons, texte: `${libelle(c)} : ${c.min} €/pers. — ${raisons.join(', ')}` });
    }
  }
  return alertes.sort((a, b) => a.prix - b.prix);
}

async function notifier(alertes, pageUrl) {
  if (!alertes.length) return;
  const corps = alertes.map((a) => '• ' + a.texte).join('\n') + (pageUrl ? `\n\n${pageUrl}` : '');
  const titre = `Alerte prix Vegas/LA : dès ${alertes[0].prix} €/pers.`;
  const taches = [];
  if (process.env.NTFY_TOPIC) {
    taches.push(
      fetch(`https://ntfy.sh/${encodeURIComponent(process.env.NTFY_TOPIC)}`, {
        method: 'POST',
        headers: { Title: encodeURIComponent(titre), Tags: 'airplane', ...(pageUrl ? { Click: pageUrl } : {}) },
        body: corps,
      })
    );
  }
  if (process.env.TELEGRAM_BOT_TOKEN && process.env.TELEGRAM_CHAT_ID) {
    taches.push(
      fetch(`https://api.telegram.org/bot${process.env.TELEGRAM_BOT_TOKEN}/sendMessage`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ chat_id: process.env.TELEGRAM_CHAT_ID, text: `${titre}\n\n${corps}` }),
      })
    );
  }
  const res = await Promise.allSettled(taches);
  res.forEach((r) => r.status === 'rejected' && console.warn('Notification échouée :', r.reason?.message));
}

export async function main() {
  const sources = await choisirSources();
  const maintenant = new Date();
  const ancien = await lireJSON(path.join(DATA, 'prix.json'), null);
  const nouveau = { maj: maintenant.toISOString(), source: null, devise: 'EUR', combinaisons: {}, alertes: [] };

  let appels = 0;
  let reussites = 0;
  for (const c of combinaisons()) {
    process.stdout.write(`${c.id} … `);
    const base = { aller: c.aller, retour_depuis: c.retour_depuis, retour_date: c.retour_date, type: c.type };
    try {
      const r = await rechercherAvecSecours(sources, c);
      appels += r.appels;
      reussites++;
      nouveau.combinaisons[c.id] = {
        ...base,
        statut: r.offres.length ? 'ok' : 'aucun',
        maj: nouveau.maj,
        min: r.offres[0]?.prix ?? null,
        source: r.source,
        groupe: r.groupe || null,
        lien_recherche: r.lienRecherche,
        offres: r.offres,
      };
      console.log(
        (r.offres.length ? `${r.offres.length} offres, dès ${r.offres[0].prix} €` : 'pas de vol trouvé') +
          (r.groupe ? `, ${r.groupe.places} places dès ${r.groupe.min} €/pers.` : '') + ` [${r.source}]`
      );
    } catch (e) {
      console.log(`ERREUR : ${e.message}`);
      const prec = ancien?.combinaisons?.[c.id];
      // On garde les derniers vrais prix connus, clairement datés, plutôt que rien.
      nouveau.combinaisons[c.id] =
        prec && prec.offres?.length
          ? { ...prec, statut: 'ancien', erreur: e.message }
          : { ...base, statut: 'erreur', erreur: e.message, min: null, offres: [] };
    }
  }

  if (!reussites) throw new Error("Aucune recherche n'a abouti : fichiers non modifiés.");

  const utilisees = [...new Set(Object.values(nouveau.combinaisons).map((c) => c.source).filter(Boolean))];
  nouveau.source = utilisees.join('+') || null;
  nouveau.alertes = calculerAlertes(ancien, nouveau);
  nouveau.appels_api = appels;

  // Historique : prix minimum par combinaison et par jour (heure de Paris)
  const histo = await lireJSON(path.join(DATA, 'historique.json'), { combinaisons: {} });
  const jour = jourParis(maintenant);
  for (const [id, c] of Object.entries(nouveau.combinaisons)) {
    if (c.statut !== 'ok') continue;
    const serie = (histo.combinaisons[id] ||= {});
    serie[jour] = serie[jour] == null ? c.min : Math.min(serie[jour], c.min);
  }

  await mkdir(DATA, { recursive: true });
  await writeFile(path.join(DATA, 'prix.json'), JSON.stringify(nouveau, null, 1) + '\n');
  await writeFile(path.join(DATA, 'historique.json'), JSON.stringify(histo, null, 1) + '\n');
  console.log(`\n${reussites}/${combinaisons().length} recherches réussies, ${appels} appels API, ${nouveau.alertes.length} alerte(s).`);
  nouveau.alertes.forEach((a) => console.log('ALERTE ' + a.texte));

  await notifier(nouveau.alertes, process.env.PAGE_URL);
}

if (process.argv[1] && import.meta.url === pathToFileURL(process.argv[1]).href) {
  main().catch((e) => {
    console.error('\n' + e.message);
    process.exit(1);
  });
}
