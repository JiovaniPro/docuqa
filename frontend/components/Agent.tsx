"use client";

import { useState } from "react";
import { Answer } from "@/components/Answer";
import { SourcePanel } from "@/components/SourcePanel";
import { asSource, type Citation, type Score, SCORES } from "@/lib/agent";
import type { Source } from "@/lib/api";

const SCORE_STYLE: Record<Score, string> = {
  chaud: "bg-red-50 text-red-900 ring-red-200",
  tiede: "bg-amber-50 text-amber-900 ring-amber-200",
  froid: "bg-sky-50 text-sky-900 ring-sky-200",
};

export function Pill({ children, style = "bg-slate-100 text-slate-800 ring-slate-200" }: { children: React.ReactNode; style?: string }) {
  return <span className={`inline-flex rounded-full px-2.5 py-0.5 text-xs font-semibold whitespace-nowrap ring-1 ${style}`}>{children}</span>;
}

export function ScoreBadge({ score }: { score: Score | null }) {
  return score ? <Pill style={SCORE_STYLE[score]}>{SCORES[score]}</Pill> : <Pill>Non qualifié</Pill>;
}

/** Texte avec citations cliquables, ouvrant le passage comme dans la discussion DocuQA. */
export function Cited({ text, citations }: { text: string; citations: Citation[] }) {
  const [source, setSource] = useState<Source | null>(null);
  return (
    <>
      <Answer text={text} sources={citations.map(asSource)} onCite={setSource} />
      {source && <SourcePanel source={source} onClose={() => setSource(null)} />}
    </>
  );
}

/** Page du back-office : titre, contenu défilant, erreur de chargement. */
export function Page({
  title,
  intro,
  error,
  children,
}: {
  title: string;
  intro?: React.ReactNode;
  error?: string;
  children: React.ReactNode;
}) {
  return (
    // Focalisable : une page sans champ actif (profil en lecture seule) doit défiler au clavier.
    <div tabIndex={0} role="region" aria-label={title} className="flex-1 overflow-y-auto">
      <div className="mx-auto max-w-4xl space-y-6 px-4 py-6 md:px-8 md:py-10">
        <div>
          <h2 className="text-2xl font-bold break-words">{title}</h2>
          {intro && <p className="mt-1 text-slate-600">{intro}</p>}
        </div>
        {error && (
          <p role="alert" className="alert">
            {error}
          </p>
        )}
        {children}
      </div>
    </div>
  );
}

export const Loading = () => (
  <p role="status" className="text-sm text-slate-600">
    Chargement…
  </p>
);

export const when = (iso: string) =>
  new Date(iso).toLocaleString("fr-FR", { day: "numeric", month: "short", hour: "2-digit", minute: "2-digit" });
