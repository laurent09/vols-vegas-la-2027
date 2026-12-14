# ✈️ Vols Vegas / LA 2027 — comparateur de prix

Page publique qui affiche les **vrais prix** des vols Paris → Las Vegas (23 ou 24 oct. 2027),
retour depuis Las Vegas (25-26 oct.) ou depuis Los Angeles (2 au 6 nov.), mise à jour
automatiquement à **8h30 et 19h30 (heure de Paris)**. Recherche de prix uniquement, aucune réservation.

## Contenu

| Fichier | Rôle |
|---|---|
| `index.html` | La page (une seule page, pensée pour le téléphone). Elle lit `data/prix.json`. |
| `scripts/maj-prix.mjs` | Lance les 14 recherches, écrit `data/prix.json` et `data/historique.json`, envoie les alertes. |
| `scripts/serpapi.mjs` | Source SerpApi (Google Flights). |
| `scripts/duffel.mjs` | Source Duffel (offres des compagnies). |
| `scripts/config.mjs` | Dates, seuils d'alerte (600 € / 650 €), nombre d'offres, escales max. |
| `.github/workflows/prix.yml` | Tâche GitHub Actions : 2 fois par jour + lancement manuel, puis publication sur GitHub Pages. |

Aucune dépendance à installer (Node 22, `fetch` intégré).

## Mise en route

### 1. Créer le dépôt sur GitHub
1. Sur github.com : **New repository** → nom `vols-vegas-la-2027` → **Public** (GitHub Pages gratuit
   exige un dépôt public) → ne cochez rien d'autre → **Create repository**.
2. Envoyez ce dossier :
   ```bash
   git remote add origin https://github.com/VOTRE-COMPTE/vols-vegas-la-2027.git
   git push -u origin main
   ```

### 2. Obtenir une clé API (une seule suffit)

**SerpApi (recommandé, le plus simple)** — résultats Google Flights.
1. Créez un compte sur serpapi.com, puis copiez votre clé dans *Dashboard → Your Private API Key*.
2. Consommation : 14 recherches + 1 recherche « détail du retour » par combinaison = **28 par
   mise à jour**, soit environ **1 700 par mois** à 2 mises à jour par jour. L'offre gratuite
   (environ 250/mois) suffit pour tester quelques jours ; ensuite il faut une offre payante
   (vérifiez les tarifs actuels sur serpapi.com/pricing).
3. Réglage du quota : variable de dépôt `SERPAPI_DETAILS_RETOUR` (Settings → Secrets and variables →
   Actions → onglet **Variables**). `0` = horaires du retour jamais récupérés (14 recherches par mise à jour,
   ~870/mois) ; `1` (défaut) = horaires du retour pour l'offre la moins chère ; `5` = pour toutes les
   offres (~84 par mise à jour). Le prix affiché inclut **toujours** le retour, quel que soit le réglage.

**Duffel (alternative)** — un seul appel par recherche donne tout (horaires aller et retour).
Il faut un compte Duffel passé en mode **live** (jeton qui commence par `duffel_live_`) ;
un jeton de test donne des offres fictives et est volontairement refusé par le script.

### 3. Ajouter la clé dans les secrets GitHub
Dépôt → **Settings** → **Secrets and variables** → **Actions** → **New repository secret** :
- Nom `SERPAPI_KEY`, valeur = votre clé SerpApi
  (ou nom `DUFFEL_TOKEN`, valeur = votre jeton Duffel live).

La clé n'apparaît jamais dans le code ni dans la page.

### 4. Activer GitHub Pages
Dépôt → **Settings** → **Pages** → *Build and deployment* → **Source : GitHub Actions**.

### 5. Premier lancement manuel
Dépôt → onglet **Actions** → **Mise à jour des prix** → **Run workflow** → **Run workflow**.
Au bout de 1 à 3 minutes :
- l'étape « Recherche des prix » liste les 14 recherches et le prix le moins cher de chacune ;
- un commit « Prix du … » ajoute les données ;
- la page est en ligne à `https://VOTRE-COMPTE.github.io/vols-vegas-la-2027/` (lien aussi visible
  dans l'étape « publier »). C'est ce lien que vous partagez.

Si l'étape échoue avec une erreur de clé, vérifiez le nom exact du secret.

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
- **Recherches** : 2 allers × 7 retours = 14. Retour Las Vegas = aller-retour ; retour Los Angeles =
  billet multi-destinations (Paris → LAS + LAX → Paris). Paris = CDG et Orly. Classe éco, 1 adulte,
  direct ou 1 escale. On garde les 5 offres les moins chères.
- **Prix** = toujours celui d'un seul billet aller + retour, jamais deux allers simples additionnés.
- **Jamais de prix inventé** : sans résultat, la page affiche « pas de vol trouvé ». Si une recherche
  échoue, la page montre les derniers vrais prix connus avec leur date ; si toutes échouent, rien
  n'est modifié et le workflow est marqué en échec (GitHub vous envoie un e-mail).
- **Historique** : `data/historique.json` garde le prix minimum par combinaison et par jour ;
  il alimente le graphique de la page.
- **Bouton « Vérifier sur Google Flights »** : recherche préremplie (dates, aéroports, nombre de personnes).
  Avec SerpApi, « Voir l'offre » ouvre la recherche Google Flights exacte qui a donné ces prix.
  Duffel ne fournit pas de page publique pour ses offres, ce bouton n'apparaît donc pas avec cette source.

## Lancer à la main sur un ordinateur
```bash
SERPAPI_KEY=xxx node scripts/maj-prix.mjs
python3 -m http.server   # puis ouvrir http://localhost:8000
```
