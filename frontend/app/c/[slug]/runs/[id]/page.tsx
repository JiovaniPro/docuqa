"use client";

import Link from "next/link";
import { useParams } from "next/navigation";
import { useState } from "react";
import { Loading, Page, Pill } from "@/components/Agent";
import { Shell } from "@/components/Shell";
import { type RunDetail, RUN_STATUS, TOOLS, TRIGGERS, usePoll } from "@/lib/agent";

const seconds = (ms: number | null) => (ms === null ? "—" : `${(ms / 1000).toLocaleString("fr-FR", { maximumFractionDigits: 1 })} s`);

function Trace({ slug, id }: { slug: string; id: string }) {
  const [live, setLive] = useState(3000);
  const { data, error } = usePoll<RunDetail>(`/runs/${encodeURIComponent(id)}`, live);
  const wanted = data && data.statut !== "en_cours" ? 0 : 3000;
  if (data && wanted !== live) setLive(wanted); // inutile de relire un tour terminé

  const duration = data?.fin ? new Date(data.fin).getTime() - new Date(data.debut).getTime() : null;
  const facts = data && [
    ["Déclencheur", TRIGGERS[data.declencheur] ?? data.declencheur],
    ["Statut", RUN_STATUS[data.statut] ?? data.statut],
    ["Raison d’arrêt", data.raison_arret ?? "—"],
    ["Appels au modèle", data.nb_etapes],
    ["Durée", seconds(duration)],
    ["Modèle principal", data.modele_principal ?? "—"],
    ["Bascule vers le secours", data.bascule_groq ? "Oui (Groq)" : "Non"],
  ];

  return (
    <Page title={`Trace du tour n° ${id}`} intro="Chaque étape de l’agent, dans l’ordre." error={error}>
      {!data || !facts ? (
        !error && <Loading />
      ) : (
        <>
          <Link href={`/c/${slug}/prospects/${data.prospect_id}`} className="inline-block text-sm font-semibold text-brand-700 underline">
            Fiche du prospect
          </Link>
          <dl className="card grid gap-3 p-4 sm:grid-cols-2 sm:p-5">
            {facts.map(([label, value]) => (
              <div key={label}>
                <dt className="text-sm text-slate-600">{label}</dt>
                <dd className="font-semibold break-words">{value}</dd>
              </div>
            ))}
          </dl>

          <section aria-labelledby="steps-title" className="space-y-3">
            <h3 id="steps-title" className="text-lg font-bold">
              Étapes
            </h3>
            <ol className="space-y-3">
              {data.outils.map((step) => (
                <li key={step.ordre} className="card space-y-2 p-4">
                  <p className="flex flex-wrap items-center gap-2">
                    <span className="mr-auto font-semibold">
                      {step.ordre}. {TOOLS[step.outil] ?? step.outil}
                    </span>
                    {step.erreur && <Pill style="bg-red-50 text-red-900 ring-red-200">Erreur</Pill>}
                    <span className="text-sm text-slate-600">{seconds(step.duree_ms)}</span>
                  </p>
                  <p className="text-sm break-words whitespace-pre-wrap">{step.erreur ?? step.resultat_resume}</p>
                  <details>
                    <summary className="cursor-pointer text-sm font-semibold text-brand-700">Arguments</summary>
                    <pre tabIndex={0} className="mt-2 overflow-x-auto rounded-xl bg-slate-100 p-3 text-xs whitespace-pre-wrap break-words">
                      {JSON.stringify(step.arguments, null, 2)}
                    </pre>
                  </details>
                </li>
              ))}
            </ol>
          </section>

          <section aria-labelledby="calls-title" className="space-y-3">
            <h3 id="calls-title" className="text-lg font-bold">
              Appels aux modèles
            </h3>
            {data.appels.length === 0 ? (
              <p className="card p-4 text-sm text-slate-600">Aucun appel pendant ce tour.</p>
            ) : (
              <div tabIndex={0} role="region" aria-label="Tableau des appels" className="card overflow-x-auto">
                <table className="w-full min-w-[36rem] text-left text-sm">
                  <thead className="border-b border-slate-200 text-slate-600">
                    <tr>
                      {["Usage", "Modèle", "Résultat", "Durée", "Tokens"].map((title) => (
                        <th key={title} scope="col" className="px-4 py-3 font-semibold">
                          {title}
                        </th>
                      ))}
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-slate-100">
                    {data.appels.map((c, i) => (
                      <tr key={i}>
                        <td className="px-4 py-2">{c.operation === "embed_query" ? "Recherche" : "Génération"}</td>
                        <td className="px-4 py-2 break-all">
                          {c.modele}
                          {c.fournisseur === "groq" && " (secours)"}
                        </td>
                        <td className="px-4 py-2">{c.reussi ? "Réussi" : `Échec : ${c.erreur}`}</td>
                        <td className="px-4 py-2 whitespace-nowrap">{seconds(c.duree_ms)}</td>
                        <td className="px-4 py-2 whitespace-nowrap">
                          {c.input_tokens === null ? "—" : `${c.input_tokens} / ${c.output_tokens}`}
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            )}
          </section>
        </>
      )}
    </Page>
  );
}

export default function RunPage() {
  const { slug, id } = useParams<{ slug: string; id: string }>();
  return <Shell slug={slug}>{() => <Trace key={id} slug={slug} id={id} />}</Shell>;
}
