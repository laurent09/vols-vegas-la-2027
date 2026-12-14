// Paramètres du voyage — modifier ici si les dates changent.

export const DEPART = { codes: ['CDG', 'ORY'], ville: 'Paris', codeVille: 'PAR' };

export const ALLERS = ['2027-10-22', '2027-10-23', '2027-10-24'];

// type "vegas"  = aller-retour Paris ↔ Las Vegas
// type "la"     = multi-destinations Paris → Las Vegas, puis Los Angeles → Paris
export const RETOURS = [
  { depuis: 'LAS', date: '2027-10-25', type: 'vegas' },
  { depuis: 'LAS', date: '2027-10-26', type: 'vegas' },
  { depuis: 'LAX', date: '2027-11-02', type: 'la' },
  { depuis: 'LAX', date: '2027-11-03', type: 'la' },
  { depuis: 'LAX', date: '2027-11-04', type: 'la' },
  { depuis: 'LAX', date: '2027-11-05', type: 'la' },
  { depuis: 'LAX', date: '2027-11-06', type: 'la' },
];

// Seuils d'alerte en € par personne
export const SEUILS = { la: 650, vegas: 600 };

// Nombre d'offres conservées par recherche
export const NB_OFFRES = 12;

// Escales maximum par trajet (0 = direct seulement, 2 = jusqu à 2 escales)
export const MAX_ESCALES = 2;

export function combinaisons() {
  const out = [];
  for (const aller of ALLERS) {
    for (const r of RETOURS) {
      out.push({
        id: `${aller}_${r.depuis}_${r.date}`,
        aller,
        retour_depuis: r.depuis,
        retour_date: r.date,
        type: r.type,
      });
    }
  }
  return out;
}
