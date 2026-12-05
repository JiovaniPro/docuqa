"use client";

import { useState } from "react";
import { Answer } from "@/components/Answer";
import { Icon } from "@/components/Icons";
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
export function Cited({ text, citations, chips = false }: { text: string; citations: Citation[]; chips?: boolean }) {
  const [source, setSource] = useState<Source | null>(null);
  return (
    <>
      <Answer text={text} sources={citations.map(asSource)} onCite={setSource} />
      {chips && citations.length > 0 && (
        <ul aria-label="Sources" className="mt-2 flex flex-wrap gap-2">
          {citations.map((c) => (
            <li key={c.n}>
              <button type="button" onClick={() => setSource(asSource(c))} className="inline-flex min-h-8 cursor-pointer items-center gap-1.5 rounded-full bg-brand-100 px-3 text-xs font-bold break-all text-brand-900 transition-transform hover:-translate-y-0.5">
                <Icon name="file" className="size-3.5" />
                {c.document}, p. {c.page}
              </button>
            </li>
          ))}
        </ul>
      )}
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
