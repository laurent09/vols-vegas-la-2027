# ✈️ Vols Vegas / LA 2027 — comparateur de prix

Page publique qui affiche les **vrais prix** des vols Paris → Las Vegas (22, 23 ou 24 oct. 2027),
retour depuis Las Vegas (25-26 oct.) ou depuis Los Angeles (2 au 6 nov.), mise à jour
automatiquement à **8h30 et 19h30 (heure de Paris)**. Recherche de prix uniquement, aucune réservation.

## Contenu

| Fichier | Rôle |
|---|---|
| `index.html` | La page (une seule page, pensée pour le téléphone). Elle lit `data/prix.json`. |
| `scripts/maj-prix.mjs` | Lance les 14 recherches, écrit `data/prix.json` et `data/historique.json`, envoie les alertes. |
| `scripts/google_flights.py` + `scripts/google.mjs` | Source gratuite : Google Flights lu directement. |
| `scripts/serpapi.mjs` | Source de secours SerpApi (Google Flights). |
| `scripts/duffel.mjs` | Source de secours Duffel (offres des compagnies). |
| `scripts/config.mjs` | Dates, seuils d'alerte (600 € / 650 €), nombre d'offres, escales max. |
| `.github/workflows/prix.yml` | Tâche GitHub Actions : 2 fois par jour + lancement manuel, puis publication sur GitHub Pages. |

Node 22 et Python 3.12 (installés automatiquement par le workflow).

## Mise en route

### 1. Créer le dépôt sur GitHub
1. Sur github.com : **New repository** → nom `vols-vegas-la-2027` → **Public** (GitHub Pages gratuit
   exige un dépôt public) → ne cochez rien d'autre → **Create repository**.
2. Envoyez ce dossier :
   ```bash
   git remote add origin https://github.com/VOTRE-COMPTE/vols-vegas-la-2027.git
   git push -u origin main
   ```

### 2. Source des prix : gratuite par défaut
**Rien à configurer.** Le workflow lit Google Flights directement, avec la bibliothèque libre
[faster-flights](https://pypi.org/project/faster-flights/) (version figée dans `requirements.txt`). C'est gratuit et sans limite.

Ce n'est pas une API officielle : si Google change son site ou bloque la recherche, ça peut tomber en panne.
Dans ce cas la page garde les derniers vrais prix avec leur date, et le workflow le signale dans son journal.

Pour chaque combinaison de dates, le script fait :
- une recherche pour **1 personne** (jusqu'à 12 offres variées : direct, 1 escale, 2 escales) ;
- les horaires du retour pour l'offre la moins chère, gardés **seulement si Google redonne le même prix total** ;
- des pauses entre les questions : si on va trop vite, Google répond « trop de requêtes » (erreur 429).
  Les combinaisons qui échouent gardent leurs derniers vrais prix (datés) et seront refaites à la mise à jour suivante.

- une seconde recherche pour **9 places** (`GROUPE_RECHERCHE=9`, le maximum par réservation) : une compagnie
  vend souvent peu de places au tarif le plus bas, donc le prix par personne peut monter pour un groupe.
  La page affiche les deux prix et calcule le total du groupe avec le prix « 9 places ».
  Mettre la variable `GROUPE_RECHERCHE` à `1` désactive cette seconde recherche.

### 3. Secours facultatif : une clé API
Si Google bloque, le script peut passer automatiquement par une API officielle. Il suffit d'ajouter **un**
de ces secrets (Settings → Secrets and variables → Actions → New repository secret) :
- `SERPAPI_KEY` : clé SerpApi (serpapi.com, environ 250 recherches gratuites par mois). En secours,
  14 recherches par mise à jour : l'offre gratuite tient quelques jours de panne.
- `DUFFEL_TOKEN` : jeton Duffel **live** (un jeton de test est refusé car ses offres sont fictives).

Réglages possibles (onglet **Variables**, même page) : `GOOGLE_DETAILS_RETOUR` (1), `GROUPE_RECHERCHE` (1),
`SERPAPI_DETAILS_RETOUR` (0), `DESACTIVER_GOOGLE` (`1` pour n'utiliser que l'API).

### 4. Activer GitHub Pages
Dépôt → **Settings** → **Pages** → *Build and deployment* → **Source : GitHub Actions**.

### 5. Premier lancement manuel
Dépôt → onglet **Actions** → **Mise à jour des prix** → **Run workflow** → **Run workflow**.
Au bout de 1 à 3 minutes :
- l'étape « Recherche des prix » liste les 14 recherches et le prix le moins cher de chacune ;
- un commit « Prix du … » ajoute les données ;
- la page est en ligne à `https://VOTRE-COMPTE.github.io/vols-vegas-la-2027/` (lien aussi visible
  dans l'étape « publier »). C'est ce lien que vous partagez.

Si toutes les recherches échouent, le journal de l'étape « Recherche des prix » indique pourquoi (Google bloqué, clé invalide…).

### 6. Alertes (facultatif)
Une alerte part quand le prix le plus bas d'une combinaison **baisse** par rapport à la mise à jour
précédente, ou **passe sous** 650 €/pers. (retour LA) ou 600 €/pers. (retour Las Vegas).
Elle s'affiche aussi en bandeau en haut de la page.
- **ntfy** (le plus simple) : installez l'application ntfy, abonnez-vous à un sujet au nom difficile
  à deviner (ex. `vegas-2027-k8f3q`), puis créez le secret `NTFY_TOPIC` avec ce nom.
- **Telegram** : secrets `TELEGRAM_BOT_TOKEN` (créé avec @BotFather) et `TELEGRAM_CHAT_ID`.

## Fonctionnement
- **Horaires** : GitHub ne gère que l'heure UTC ; le workflow est planifié à 6h30, 7h30, 17h30 et 18h30 UTC
  et ne garde que les deux créneaux qui tombent à 8h30 et 19h30 à Paris (été comme hiver).
  GitHub peut retarder une exécution planifiée de quelques minutes à une demi-heure.
- **Recherches** : 3 allers (22, 23 ou 24 oct.) × 7 retours = 21. Retour Las Vegas = aller-retour ; retour Los Angeles =
  billet multi-destinations (Paris → LAS + LAX → Paris). Paris = CDG (source gratuite ; la variable
  `AEROPORT_PARIS` permet de choisir ORY) ou CDG + Orly (SerpApi). Classe éco, direct, 1 ou 2 escales (`MAX_ESCALES`). On garde jusqu'à 12 offres variées : les moins chères, le meilleur direct, le meilleur avec 1 et 2 escales, le plus rapide.
- **Prix** = toujours celui d'un seul billet aller + retour, jamais deux allers simples additionnés.
- **Groupe de 10** : Google et les sites de réservation limitent à 9 passagers par réservation. La page
  indique de réserver en 2 fois (par exemple 5 + 5), le même jour, sur les mêmes vols.
- **Jamais de prix inventé** : sans résultat, la page affiche « pas de vol trouvé ». Si une recherche
  échoue, la page montre les derniers vrais prix connus avec leur date ; si toutes échouent, rien
  n'est modifié et le workflow est marqué en échec (GitHub vous envoie un e-mail).
- **Historique** : `data/historique.json` garde le prix minimum par combinaison et par jour ;
  il alimente le graphique de la page.
- **Bouton « Vérifier sur Google Flights »** : recherche préremplie (dates, aéroports, nombre de personnes).
  « Voir l'offre » ouvre la page Google Flights de ces vols précis (liste des sites où réserver)
  quand Google l'a fournie, sinon la recherche qui a donné ces prix.
  Duffel ne fournit pas de page publique pour ses offres, ce bouton n'apparaît donc pas avec cette source.

## Lancer à la main sur un ordinateur
```bash
pip install -r requirements.txt
node scripts/maj-prix.mjs            # gratuit (Google Flights direct)
python3 -m http.server   # puis ouvrir http://localhost:8000
```
