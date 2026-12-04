"use client";

import Link from "next/link";
import { useParams } from "next/navigation";
import { useState } from "react";
import { Loading, Page, Pill, ScoreBadge, when } from "@/components/Agent";
import { Icon } from "@/components/Icons";
import { Shell } from "@/components/Shell";
import { type ProspectRow, SCORES, TALK_STATUS, usePoll } from "@/lib/agent";

function Filter({
  label,
  value,
  options,
  onChange,
}: {
  label: string;
  value: string;
  options: Record<string, string>;
  onChange: (value: string) => void;
}) {
  return (
    <label className="text-sm font-semibold">
      {label}
      <select
        value={value}
        onChange={(e) => onChange(e.target.value)}
        className="mt-1 block min-h-11 rounded-xl border border-slate-300 bg-white px-3 font-normal"
      >
        <option value="">Tous</option>
        {Object.entries(options).map(([key, text]) => (
          <option key={key} value={key}>
            {text}
          </option>
        ))}
      </select>
    </label>
  );
}

function Prospects({ slug }: { slug: string }) {
  const [score, setScore] = useState("");
  const [status, setStatus] = useState("");
  const query = new URLSearchParams({ collection: slug, ...(score && { score }), ...(status && { statut: status }) });
  const { data, error } = usePoll<ProspectRow[]>(`/prospects?${query}`, 8000);

  return (
    <Page title="Prospects" intro="Les personnes qui ont écrit depuis la page contact." error={error}>
      <p className="card flex flex-wrap items-center gap-3 p-4 text-sm">
        <Icon name="chat" className="size-5 text-brand-700" />
        <span className="min-w-0 flex-1">Page contact publique de cette entreprise.</span>
        <a href={`/contact/${slug}`} target="_blank" rel="noreferrer" className="font-semibold text-brand-700 underline">
          Ouvrir la page contact
        </a>
      </p>

      <div className="flex flex-wrap gap-4">
        <Filter label="Score" value={score} options={SCORES} onChange={setScore} />
        <Filter label="Statut" value={status} options={TALK_STATUS} onChange={setStatus} />
      </div>

      {!data ? (
        !error && <Loading />
      ) : data.length === 0 ? (
        <p className="card p-10 text-center text-sm text-slate-600">
          {score || status ? "Aucun prospect avec ces filtres." : "Aucun prospect pour le moment."}
        </p>
      ) : (
        // Zone défilante accessible au clavier sur petit écran.
        <div tabIndex={0} role="region" aria-label="Tableau des prospects" className="card overflow-x-auto">
          <table className="w-full min-w-[40rem] text-left text-sm">
            <thead className="border-b border-slate-200 text-slate-600">
              <tr>
                {["Nom", "Besoin", "Score", "Statut", "Dernière activité"].map((title) => (
                  <th key={title} scope="col" className="px-4 py-3 font-semibold">
                    {title}
                  </th>
                ))}
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-100">
              {data.map((p) => (
                <tr key={p.id} className="hover:bg-slate-50">
                  <th scope="row" className="px-4 py-3">
                    <Link href={`/c/${slug}/prospects/${p.id}`} className="font-semibold text-brand-700 underline">
                      {p.nom ?? p.email ?? `Prospect n° ${p.id}`}
                    </Link>
                  </th>
                  <td className="max-w-64 px-4 py-3 break-words">{p.besoin ?? "—"}</td>
                  <td className="px-4 py-3">
                    <ScoreBadge score={p.score} />
                  </td>
                  <td className="px-4 py-3">
                    <Pill>{TALK_STATUS[p.statut] ?? p.statut}</Pill>
                  </td>
                  <td className="px-4 py-3 whitespace-nowrap">{when(p.derniere_activite)}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
    </Page>
  );
}

export default function ProspectsPage() {
  const { slug } = useParams<{ slug: string }>();
  return <Shell slug={slug}>{() => <Prospects key={slug} slug={slug} />}</Shell>;
}
