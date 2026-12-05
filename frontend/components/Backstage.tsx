"use client";

// « Voir les coulisses » : le travail de l'agent sur la conversation du visiteur, et sur elle seule.
import Link from "next/link";
import { useEffect, useRef, useState } from "react";
import { Cited, Pill, ScoreBadge } from "@/components/Agent";
import { Icon } from "@/components/Icons";
import { SourcePanel } from "@/components/SourcePanel";
import { asSource, type Citation, FIELDS, type Score, TOOLS, TRIGGERS } from "@/lib/agent";
import { message, type Source } from "@/lib/api";
import { contactApi, type Talk } from "@/lib/contact";

type Step = { outil: string; details: Record<string, unknown>; passages: Citation[]; echec: boolean };
type Data = {
  score: Score | null;
  justification: string | null;
  tours: { declencheur: string; statut: string; debut: string; etapes: Step[]; decision: { envoye: boolean; raisons: string[] } | null }[];
  attente: { raisons: string[]; reponse: string; approuvable: boolean; citations: Citation[]; relance: boolean } | null;
};

const LABELS: Record<string, string> = {
  ...FIELDS,
  question: "Question cherchée",
  zone_couverte: "Zone couverte",
  occasion: "Événement",
  commande_entreprise: "Commande d’entreprise",
  produit_precis: "Produit précis",
  nombre_personnes: "Personnes",
  citations: "Extraits cités",
  sujets_sensibles: "Sujets signalés",
  reponse_dans_extraits: "Réponse trouvée dans les extraits",
  produits_demandes: "Produits demandés",
  raison: "Raison",
  decision: "Décision",
};
const shown = (value: unknown) => (Array.isArray(value) ? value.join(", ") || "aucun" : String(value));
const DECIDE = "Dans la vraie vie, le gérant reçoit une alerte et décide depuis le back-office. Ici, vous pouvez jouer son rôle.";

function Manager({ path, talk, waiting, done }: { path: string; talk: Talk; waiting: NonNullable<Data["attente"]>; done: () => void }) {
  const [mode, setMode] = useState<"modifie" | "rejete" | null>(null);
  const [draft, setDraft] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");

  async function decide(body: { decision: string; texte?: string; consigne?: string }) {
    setBusy(true);
    setError("");
    try {
      await contactApi(`${path}/decision`, talk.token, body);
      setMode(null);
      setDraft("");
      done();
    } catch (e) {
      setError(message(e));
    }
    setBusy(false);
  }

  return (
    <section aria-labelledby="manager-title" className="card space-y-3 border-amber-300 p-4">
      <h3 id="manager-title" className="font-bold">
        Une proposition attend une décision
      </h3>
      <ul className="list-disc pl-5 text-sm">
        {waiting.raisons.map((r) => (
          <li key={r}>{r}</li>
        ))}
      </ul>
      <div className="rounded-xl border border-slate-200 p-3 text-sm">
        {waiting.reponse ? <Cited text={waiting.reponse} citations={waiting.citations} /> : "L’agent n’a rien proposé : à rédiger."}
      </div>
      <p className="text-sm text-slate-700">{DECIDE}</p>
      <p className="text-sm font-bold">Jouer le gérant</p>
      {mode ? (
        <form
          className="space-y-2"
          onSubmit={(e) => {
            e.preventDefault();
            void decide(mode === "modifie" ? { decision: mode, texte: draft } : { decision: mode, consigne: draft });
          }}
        >
          <label className="block text-sm font-semibold">
            {mode === "modifie" ? "Texte à envoyer" : "Consigne pour l’agent"}
            <textarea
              autoFocus
              required
              rows={mode === "modifie" ? 7 : 3}
              maxLength={mode === "modifie" ? 4000 : 1000}
              value={draft}
              onChange={(e) => setDraft(e.target.value)}
              className="mt-1 w-full rounded-xl border border-slate-300 bg-white p-3 text-base font-normal"
            />
          </label>
          <div className="flex flex-wrap gap-2">
            <button type="submit" className="btn-primary" disabled={busy || !draft.trim()}>
              {mode === "modifie" ? "Envoyer ma version" : "Rejeter et redemander"}
            </button>
            <button type="button" className="btn-secondary" onClick={() => setMode(null)}>
              Annuler
            </button>
          </div>
        </form>
      ) : (
        <div className="flex flex-wrap gap-2">
          {waiting.approuvable && (
            <button type="button" className="btn-primary" disabled={busy} onClick={() => void decide({ decision: "approuve" })}>
              Approuver
            </button>
          )}
          <button
            type="button"
            className="btn-secondary"
            onClick={() => {
              setDraft(waiting.approuvable ? waiting.reponse : "");
              setMode("modifie");
            }}
          >
            Modifier puis envoyer
          </button>
          <button
            type="button"
            className="btn-secondary"
            onClick={() => {
              setDraft("");
              setMode("rejete");
            }}
          >
            Rejeter avec consigne
          </button>
        </div>
      )}
      {error && (
        <p role="alert" className="alert">
          {error}
        </p>
      )}
    </section>
  );
}

function Panel({ slug, talk, onClose, onDecided }: { slug: string; talk: Talk; onClose: () => void; onDecided: () => void }) {
  const ref = useRef<HTMLDialogElement>(null);
  const [data, setData] = useState<Data>();
  const [error, setError] = useState("");
  const [attempt, setAttempt] = useState(0);
  const [source, setSource] = useState<Source | null>(null);
  const path = `conversations/${talk.id}/coulisses`;

  useEffect(() => {
    if (!ref.current?.open) ref.current?.showModal();
  }, []);

  useEffect(() => {
    let alive = true;
    let timer: ReturnType<typeof setTimeout>;
    const load = async () => {
      try {
        const next = await contactApi<Data>(path, talk.token);
        if (!alive) return;
        setData(next);
        setError("");
        // On relit tant qu'un tour est en cours.
        if (next.tours.some((t) => t.statut === "en_cours")) timer = setTimeout(load, 3000);
      } catch (e) {
        if (alive) setError(message(e));
      }
    };
    void load();
    return () => {
      alive = false;
      clearTimeout(timer);
    };
  }, [path, talk.token, attempt]);

  return (
    <dialog
      ref={ref}
      onCancel={(e) => e.stopPropagation()}
      onClose={(e) => e.target === ref.current && onClose()}
      aria-labelledby="backstage-title"
      className="mt-0 mr-0 mb-0 ml-auto h-dvh max-h-none w-full max-w-xl animate-slide bg-slate-50 p-0 text-left text-slate-800 shadow-2xl backdrop:bg-ink/60 sm:rounded-l-3xl"
    >
      <div className="flex h-full flex-col">
        <div className="flex items-start gap-3 border-b border-slate-200 bg-white p-4">
          <div className="min-w-0 flex-1">
            <h2 id="backstage-title" className="text-lg font-bold">
              Les coulisses
            </h2>
            <p className="text-sm text-slate-600">Ce que l’agent a fait sur votre conversation, et sur elle seule.</p>
          </div>
          <button type="button" className="btn-secondary" onClick={() => setAttempt((n) => n + 1)}>
            Actualiser
          </button>
          <button type="button" aria-label="Fermer les coulisses" className="btn-secondary size-11 px-0" onClick={() => ref.current?.close()}>
            <Icon name="close" />
          </button>
        </div>

        <div tabIndex={0} role="region" aria-label="Détail" className="flex-1 space-y-4 overflow-y-auto p-4">
          {error && (
            <p role="alert" className="alert">
              {error}
            </p>
          )}
          {!data ? (
            !error && <p role="status">Chargement…</p>
          ) : (
            <>
              {data.attente && (
                <Manager
                  path={path}
                  talk={talk}
                  waiting={data.attente}
                  done={() => {
                    setAttempt((n) => n + 1);
                    onDecided();
                  }}
                />
              )}
              <section aria-labelledby="score-title" className="card space-y-1 p-4">
                <div className="flex items-center gap-3">
                  <h3 id="score-title" className="mr-auto font-bold">
                    Score du prospect
                  </h3>
                  <ScoreBadge score={data.score} />
                </div>
                <p className="text-sm">{data.justification ?? "Pas encore de justification."}</p>
              </section>
              {data.tours.map((turn, i) => (
                <section key={i} aria-labelledby={`turn-${i}`} className="card space-y-3 p-4">
                  <h3 id={`turn-${i}`} className="font-bold">
                    {TRIGGERS[turn.declencheur] ?? turn.declencheur}
                  </h3>
                  <ol className="space-y-3 text-sm">
                    {turn.etapes.map((step, n) => (
                      <li key={n} className="rounded-xl bg-slate-100 p-3">
                        <p className="font-semibold">
                          {n + 1}. {TOOLS[step.outil] ?? step.outil}
                          {step.echec && <span className="ml-2 text-red-800">(refusé, l’agent a recommencé)</span>}
                        </p>
                        {Object.entries(step.details).map(([key, value]) => (
                          <p key={key} className="break-words">
                            <span className="text-slate-600">{LABELS[key] ?? key} : </span>
                            {shown(value)}
                          </p>
                        ))}
                        {step.passages.length > 0 && (
                          <ul aria-label="Passages trouvés" className="mt-2 flex flex-wrap gap-2">
                            {step.passages.map((p) => (
                              <li key={p.n}>
                                <button
                                  type="button"
                                  onClick={() => setSource(asSource(p))}
                                  className="inline-flex min-h-8 cursor-pointer items-center gap-1 rounded-full bg-brand-100 px-3 text-xs font-bold break-all text-brand-900"
                                >
                                  [{p.n}] {p.document}, p. {p.page}
                                </button>
                              </li>
                            ))}
                          </ul>
                        )}
                      </li>
                    ))}
                  </ol>
                  {turn.decision && (
                    <p className="flex flex-wrap items-center gap-2 text-sm">
                      <span className="font-semibold">Décision de la politique :</span>
                      {turn.decision.envoye ? (
                        <Pill style="bg-emerald-50 text-emerald-900 ring-emerald-200">Envoyé seul</Pill>
                      ) : (
                        <span>Transmis à l’équipe : {turn.decision.raisons.join(" ; ")}</span>
                      )}
                    </p>
                  )}
                </section>
              ))}
            </>
          )}
          <p className="flex flex-wrap gap-x-5 gap-y-2 pb-2 text-xs text-slate-600">
            <Link className="underline" prefetch={false} href={`/c/${slug}/validations`}>
              Back-office (code requis)
            </Link>
            <Link className="underline" prefetch={false} href={`/c/${slug}`}>
              DocuQA : recherche dans les documents
            </Link>
          </p>
        </div>
      </div>
      {source && <SourcePanel source={source} onClose={() => setSource(null)} />}
    </dialog>
  );
}

export function Backstage({ slug, talk, onDecided }: { slug: string; talk: Talk; onDecided: () => void }) {
  const [open, setOpen] = useState(false);
  return (
    <>
      <button type="button" aria-haspopup="dialog" className="cursor-pointer py-1 text-xs font-semibold text-slate-700 underline" onClick={() => setOpen(true)}>
        Voir les coulisses
      </button>
      {open && <Panel slug={slug} talk={talk} onClose={() => setOpen(false)} onDecided={onDecided} />}
    </>
  );
}
