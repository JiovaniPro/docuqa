// Back-office de l'agent : types, libellés et rafraîchissement périodique.
import { useEffect, useState } from "react";
import { api, message, type Source } from "@/lib/api";

export type Citation = { n: number; document: string; page: number; content: string };
export type ProspectRow = {
  id: number;
  conversation_id: number;
  nom: string | null;
  email: string | null;
  entreprise: string | null;
  besoin: string | null;
  score: Score | null;
  statut: string;
  derniere_activite: string;
  validations_en_attente: number;
};
export type Score = "chaud" | "tiede" | "froid";
export type Approval = {
  id: number;
  prospect_id: number;
  run_id: number | null;
  nom: string | null;
  email: string | null;
  score: Score | null;
  raison: string;
  reponse_proposee: string;
  citations: Citation[];
  dernier_message: string;
  relance: boolean;
  created_at: string;
};
export type Run = {
  id: number;
  prospect_id: number;
  declencheur: string;
  statut: string;
  raison_arret: string | null;
  debut: string;
  fin: string | null;
  nb_etapes: number;
  modele_principal: string | null;
  bascule_groq: boolean;
  relancable: boolean;
};
export type RunDetail = Run & {
  outils: {
    ordre: number;
    outil: string;
    arguments: Record<string, unknown>;
    resultat_resume: string | null;
    duree_ms: number | null;
    erreur: string | null;
  }[];
  appels: {
    operation: string;
    fournisseur: string;
    modele: string;
    reussi: boolean;
    duree_ms: number | null;
    input_tokens: number | null;
    output_tokens: number | null;
    erreur: string | null;
  }[];
};
export type ProspectDetail = {
  fiche: Record<string, string | number | null> & { score: Score | null };
  conversation: { id: number; statut: string; relances_envoyees: number };
  informations_manquantes: string[];
  messages: { auteur: "prospect" | "agent" | "gerant"; texte: string; citations: Citation[]; created_at: string }[];
  validations: {
    id: number;
    raison: string;
    decision: string | null;
    consigne: string | null;
    relance: boolean;
    created_at: string;
  }[];
  tours: Run[];
};
export type Profile = {
  nom: string;
  signature: string;
  ton: "vous" | "tu";
  grille: string;
  seuil_quantite_chaud: number;
  sujets_sensibles: string[];
  delai_relance_jours: number;
  max_relances: number;
  mode_envoi: "validation_toujours" | "auto_si_sur";
};

export const SCORES: Record<Score, string> = { chaud: "Chaud", tiede: "Tiède", froid: "Froid" };
export const TALK_STATUS: Record<string, string> = {
  ouverte: "En cours",
  a_valider: "À valider",
  repondue: "Répondu",
  erreur: "En erreur",
};
export const RUN_STATUS: Record<string, string> = {
  en_cours: "En cours",
  envoye: "Réponse envoyée",
  a_valider: "En attente de validation",
  erreur: "En erreur",
};
export const TRIGGERS: Record<string, string> = {
  message: "Message du prospect",
  relance: "Relance",
  reprise: "Reprise après décision",
};
export const DECISIONS: Record<string, string> = {
  approuve: "Approuvée",
  modifie: "Modifiée puis envoyée",
  rejete: "Rejetée",
  perime: "Remplacée par un nouveau message",
  abandonne: "Relance abandonnée",
};
export const TOOLS: Record<string, string> = {
  chercher_dans_documents: "Recherche dans les documents",
  enregistrer_infos_prospect: "Mise à jour de la fiche",
  qualifier_prospect: "Relevé des critères",
  proposer_reponse: "Réponse proposée",
  demander_humain: "Demande d’un humain",
  politique: "Politique d’envoi",
  decision_gerant: "Décision du gérant",
};
export const FIELDS: Record<string, string> = {
  nom: "Nom",
  email: "Adresse e-mail",
  entreprise: "Entreprise",
  besoin: "Besoin",
  quantite: "Quantité",
  date_souhaitee: "Date souhaitée",
  lieu: "Lieu",
  budget: "Budget",
};

export const asSource = (c: Citation): Source => ({ ...c, excerpt: "" });

const CHANGED = "docuqa-agent";
/** Prévient les autres affichages (le compteur) qu'une décision vient d'être prise. */
export const changed = () => window.dispatchEvent(new Event(CHANGED));

/** Relit `path` toutes les `every` millisecondes (0 : une seule fois). */
export function usePoll<T>(path: string | null, every = 0) {
  const [result, setResult] = useState<{ path: string; data?: T; error: string }>();
  const [attempt, setAttempt] = useState(0);
  useEffect(() => {
    if (!path) return;
    let alive = true;
    let timer: ReturnType<typeof setTimeout>;
    const load = async () => {
      clearTimeout(timer);
      try {
        const data: T = await (await api(path)).json();
        if (alive) setResult({ path, data, error: "" });
      } catch (e) {
        if (alive) setResult((old) => ({ path, data: old?.path === path ? old.data : undefined, error: message(e) }));
      }
      if (alive && every) timer = setTimeout(load, every);
    };
    const now = () => void load();
    window.addEventListener(CHANGED, now);
    void load();
    return () => {
      alive = false;
      clearTimeout(timer);
      window.removeEventListener(CHANGED, now);
    };
  }, [path, every, attempt]);
  const current = result?.path === path ? result : undefined;
  return { data: current?.data, error: current?.error ?? "", refresh: () => setAttempt((n) => n + 1) };
}
