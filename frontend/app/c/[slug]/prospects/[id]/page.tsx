"use client";

import Link from "next/link";
import { useParams } from "next/navigation";
import { Cited, Loading, Page, Pill, ScoreBadge, when } from "@/components/Agent";
import { Shell } from "@/components/Shell";
import { DECISIONS, FIELDS, type ProspectDetail, RUN_STATUS, TRIGGERS, usePoll } from "@/lib/agent";

const AUTHORS = { prospect: "Prospect", agent: "Agent", gerant: "Gérant" };

function Detail({ slug, id }: { slug: string; id: string }) {
  const { data, error } = usePoll<ProspectDetail>(`/prospects/${encodeURIComponent(id)}`, 6000);
  const card = data?.fiche;
  return (
    <Page title={String(card?.nom ?? card?.email ?? "Fiche prospect")} error={error}>
      <Link href={`/c/${slug}/prospects`} className="inline-block text-sm font-semibold text-brand-700 underline">
        Tous les prospects
      </Link>
      {!data || !card ? (
        !error && <Loading />
      ) : (
        <>
          <section aria-labelledby="score-title" className="card space-y-2 p-4 sm:p-5">
            <div className="flex flex-wrap items-center gap-3">
              <h3 id="score-title" className="mr-auto text-lg font-bold">
                Qualification
              </h3>
              <ScoreBadge score={card.score} />
            </div>
            <p className="text-sm">{card.justification_score ?? "Pas encore de justification."}</p>
          </section>

          <section aria-labelledby="card-title" className="card space-y-3 p-4 sm:p-5">
            <h3 id="card-title" className="text-lg font-bold">
              Informations extraites
            </h3>
            <dl className="grid gap-3 sm:grid-cols-2">
              {Object.entries(FIELDS).map(([key, label]) => (
                <div key={key}>
                  <dt className="text-sm text-slate-600">{label}</dt>
                  <dd className="font-semibold break-words">{card[key] ?? <span className="font-normal text-slate-600">Non communiqué</span>}</dd>
                </div>
              ))}
            </dl>
          </section>

          <section aria-labelledby="talk-title" className="space-y-3">
            <h3 id="talk-title" className="text-lg font-bold">
              Conversation
            </h3>
            <p className="text-sm text-slate-600">Relances envoyées : {data.conversation.relances_envoyees}</p>
            <ol className="space-y-3">
              {data.messages.map((m, i) => (
                <li key={i} className={`card p-4 ${m.auteur === "prospect" ? "bg-slate-100" : ""}`}>
                  <p className="mb-1 text-xs font-bold text-slate-600">
                    {AUTHORS[m.auteur]} · {when(m.created_at)}
                  </p>
                  <Cited text={m.texte} citations={m.citations} />
                </li>
              ))}
            </ol>
          </section>

          {data.validations.length > 0 && (
            <section aria-labelledby="approvals-title" className="space-y-3">
              <h3 id="approvals-title" className="text-lg font-bold">
                Validations
              </h3>
              <ul className="card divide-y divide-slate-100">
                {data.validations.map((v) => (
                  <li key={v.id} className="space-y-1 p-4 text-sm">
                    <p className="flex flex-wrap items-center gap-2">
                      <Pill>{v.decision ? DECISIONS[v.decision] : "En attente"}</Pill>
                      {v.relance && <span className="font-semibold">Relance</span>}
                      <span className="text-slate-600">{when(v.created_at)}</span>
                      {!v.decision && (
                        <Link href={`/c/${slug}/validations`} className="font-semibold text-brand-700 underline">
                          Traiter
                        </Link>
                      )}
                    </p>
                    <p className="break-words">{v.raison}</p>
                    {v.consigne && <p className="break-words">Consigne : {v.consigne}</p>}
                  </li>
                ))}
              </ul>
            </section>
          )}

          <section aria-labelledby="runs-title" className="space-y-3">
            <h3 id="runs-title" className="text-lg font-bold">
              Tours de l’agent
            </h3>
            <ul className="card divide-y divide-slate-100">
              {data.tours.map((run) => (
                <li key={run.id} className="flex flex-wrap items-center gap-3 p-4 text-sm">
                  <Link href={`/c/${slug}/runs/${run.id}`} className="font-semibold text-brand-700 underline">
                    Trace du tour n° {run.id}
                  </Link>
                  <span className="mr-auto text-slate-600">
                    {TRIGGERS[run.declencheur]} · {when(run.debut)}
                  </span>
                  <Pill>{RUN_STATUS[run.statut] ?? run.statut}</Pill>
                </li>
              ))}
            </ul>
          </section>
        </>
      )}
    </Page>
  );
}

export default function ProspectPage() {
  const { slug, id } = useParams<{ slug: string; id: string }>();
  return <Shell slug={slug}>{() => <Detail key={id} slug={slug} id={id} />}</Shell>;
}
