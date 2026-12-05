// Les deux entreprises fictives : couleurs et contenu de leur vitrine, recopiés de demo-docs/.
// Données pures : lisibles côté serveur comme côté navigateur.

export type Theme = { head: string; accent: string; page: string };
// Blanc lisible sur chaque couleur. Les espaces privés gardent celles de DocuQA.
export const THEMES: Record<string, Theme> = {
  "boulangerie-demo": { head: "#4a2610", accent: "#8a4a14", page: "#fdf7f0" },
  "ecommerce-demo": { head: "#16372b", accent: "#1f6048", page: "#f2f7f4" },
};
export const DEFAULT_THEME: Theme = { head: "#092c50", accent: "#09665d", page: "#f8fafc" };

type Lines = [label: string, value: string][];
export type Shop = {
  nom: string;
  accroche: string;
  presentation: string[];
  produits: { titre: string; articles: { nom: string; prix: string; detail: string }[] }[];
  notesProduits: string;
  horaires: { titre: string; lignes: Lines; notes: string[] };
  livraison: { intro: string; lignes: Lines; notes: string[] };
  contact: Lines;
};

export const SHOPS: Record<string, Shop> = {
  "boulangerie-demo": {
    nom: "Le Fournil des Trois Tilleuls",
    accroche: "Boulangerie-pâtisserie artisanale à Angers",
    presentation: [
      "Pains au levain, viennoiseries au beurre et pâtisseries sur commande. Les artisans lancent la première fournée à 4 h 00.",
      "Les commandes se prennent en boutique ou par téléphone. Un atelier « pain au levain » a lieu le premier samedi après-midi de chaque mois : 55 € par personne, 6 participants au maximum.",
    ],
    produits: [
      {
        titre: "Pains",
        articles: [
          { nom: "Baguette de tradition", prix: "1,35 €", detail: "250 g, farine Label Rouge, fermentation lente de 24 heures." },
          { nom: "Pain au levain", prix: "6,80 € le kilo", detail: "Farine de blé moulue sur meule, fermentation de 36 heures." },
          { nom: "Pain complet", prix: "3,20 €", detail: "500 g, farine complète de blé issue de l’agriculture biologique." },
          { nom: "Pain aux noix", prix: "4,60 €", detail: "400 g, disponible les vendredis et samedis." },
        ],
      },
      {
        titre: "Viennoiseries",
        articles: [
          { nom: "Croissant au beurre", prix: "1,25 €", detail: "Pur beurre AOP Charentes-Poitou, tourage sur place." },
          { nom: "Pain au chocolat", prix: "1,40 €", detail: "Deux barres de chocolat noir à 48 % de cacao." },
          { nom: "Brioche nanterre", prix: "7,90 €", detail: "450 g, sur commande en semaine, en boutique le dimanche." },
        ],
      },
      {
        titre: "Pâtisseries sur commande",
        articles: [
          { nom: "Tarte aux pommes", prix: "18,50 € (6 personnes)", detail: "Pommes du Maine-et-Loire. Commande 48 heures à l’avance." },
          { nom: "Paris-Brest", prix: "27,00 € (6 personnes)", detail: "Crème au praliné noisette maison. Commande 48 heures à l’avance." },
          { nom: "Gâteau d’anniversaire", prix: "dès 4,50 € la part", detail: "8 parts au minimum, commande 5 jours à l’avance." },
          { nom: "Pièce montée de choux", prix: "5,50 € la part", detail: "20 parts au minimum, commande 7 jours à l’avance." },
        ],
      },
    ],
    notesProduits:
      "La liste des allergènes de chaque produit est consultable en boutique. Des traces de gluten, lait, œufs, fruits à coque, sésame et soja peuvent être présentes dans tous les produits.",
    horaires: {
      titre: "Horaires de la boutique",
      lignes: [
        ["Lundi", "Fermé"],
        ["Du mardi au samedi", "7 h 00 – 19 h 30, sans interruption"],
        ["Dimanche", "7 h 30 – 13 h 00"],
        ["Jours fériés", "7 h 30 – 13 h 00"],
      ],
      notes: ["Fermé le 1er janvier, le 1er mai et le 25 décembre.", "Fermeture annuelle du 3 au 24 août inclus."],
    },
    livraison: {
      intro: "Livraison dans un rayon de 8 kilomètres autour de la boutique.",
      lignes: [
        ["Jours", "Du mardi au samedi, entre 9 h 00 et 12 h 00"],
        ["Commande minimale", "25 €"],
        ["Frais", "6 €, offerts à partir de 60 € d’achat"],
      ],
      notes: ["Aucune livraison le dimanche."],
    },
    contact: [
      ["Adresse", "14 rue des Trois Tilleuls, 49000 Angers"],
      ["Téléphone", "01 99 00 14 27"],
      ["E-mail", "bonjour@fournil-tilleuls.example (pas de prise de commande)"],
      ["Accès", "Tramway « Les Tilleuls » à 150 mètres, rampe à gauche de l’entrée"],
    ],
  },
  "ecommerce-demo": {
    nom: "Atelier Cordelune",
    accroche: "Sacs et accessoires de voyage, vendus en ligne",
    presentation: [
      "Une boutique en ligne spécialisée dans les sacs et accessoires de voyage, en coton ciré, coton biologique et laine.",
      "Les coutures et fermetures des sacs sont garanties 5 ans. Vous disposez de 30 jours après réception pour retourner un article.",
    ],
    produits: [
      {
        titre: "Sacs",
        articles: [
          { nom: "Sac à dos Brume 22 L", prix: "89 €", detail: "Coton ciré, compartiment pour ordinateur jusqu’à 15 pouces." },
          { nom: "Besace Rivage", prix: "64 €", detail: "Coton biologique épais, 9 litres, bandoulière réglable." },
          { nom: "Sac week-end Grand Large 45 L", prix: "135 €", detail: "Coton ciré, poche à chaussures séparée." },
        ],
      },
      {
        titre: "Accessoires",
        articles: [
          { nom: "Gourde isotherme Sillage 750 ml", prix: "24 €", detail: "Acier inoxydable à double paroi." },
          { nom: "Plaid de voyage Vigie", prix: "119 €", detail: "100 % laine, 130 x 170 cm, tissé en France." },
          { nom: "Trousse de toilette Escale", prix: "29 €", detail: "Coton ciré, doublure imperméable ; initiales brodées pour 8 €." },
          { nom: "Baume d’entretien", prix: "12 €", detail: "Pot de 100 ml à la cire d’abeille." },
        ],
      },
    ],
    notesProduits: "Prix toutes taxes comprises, hors frais de livraison, dans la limite des stocks disponibles.",
    horaires: {
      titre: "Horaires du service client",
      lignes: [
        ["Du lundi au vendredi", "9 h 00 – 18 h 00"],
        ["Samedi", "10 h 00 – 13 h 00"],
        ["Dimanche et jours fériés", "Fermé"],
      ],
      notes: ["Expéditions du lundi au vendredi.", "Expéditions suspendues du 24 décembre au 1er janvier inclus."],
    },
    livraison: {
      intro: "Livraison en France métropolitaine, en Belgique et en Suisse.",
      lignes: [
        ["Colissimo à domicile", "5,90 €, en 48 à 72 heures"],
        ["Point relais", "3,90 €, en 3 à 5 jours ouvrés"],
        ["Express", "12,50 €, le lendemain pour une commande validée avant 12 h 00"],
        ["Belgique et Suisse", "9,90 €, en 4 à 7 jours ouvrés"],
      ],
      notes: [
        "En France métropolitaine, Colissimo et point relais sont offerts à partir de 75 € d’achat.",
        "Aucune autre destination n’est desservie, y compris l’outre-mer.",
      ],
    },
    contact: [
      ["Téléphone", "01 99 00 58 63"],
      ["E-mail", "contact@atelier-cordelune.example"],
      ["Retours", "8 quai des Cordiers, 44000 Nantes (entrepôt fermé au public)"],
    ],
  },
};
