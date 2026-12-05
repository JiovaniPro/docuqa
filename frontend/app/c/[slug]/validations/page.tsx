"use client";

import Link from "next/link";
import { useParams } from "next/navigation";
import { useState } from "react";
import { Cited, Loading, Page, Pill, ScoreBadge, when } from "@/components/Agent";
import { Shell } from "@/components/Shell";
import { type Approval, changed, type Run, usePoll } from "@/lib/agent";
import { api, message } from "@/lib/api";

const EVERY = 3000;

function Card({ slug, item }: { slug: string; item: Approval }) {
  const [mode, setMode] = useState<"modifie" | "rejete" | null>(null);
  const [draft, setDraft] = useState("");
  const [instruction, setInstruction] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const empty = !item.reponse_proposee;
  const who = item.nom ?? item.email ?? `Prospect n° ${item.prospect_id}`;

  async function decide(body: { decision: string; texte?: string; consigne?: string }) {
    setBusy(true);
    setError("");
    try {
      await api(`/approvals/${item.id}`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify(body),
      });
    } catch (e) {
      setError(message(e));
      setBusy(false);
    }
    changed();
  }

  return (
    <li className="card animate-rise space-y-4 p-4 sm:p-5">
      <div className="flex flex-wrap items-center gap-2">
        <h3 className="mr-auto text-lg font-bold break-words">{who}</h3>
        {item.relance && <Pill style="bg-violet-50 text-violet-900 ring-violet-200">Relance</Pill>}
        <ScoreBadge score={item.score} />
        <span className="text-sm text-slate-600">{when(item.created_at)}</span>
      </div>

      <div>
        <p className="text-sm font-semibold">Pourquoi votre validation</p>
        <ul className="mt-1 list-disc pl-5 text-sm text-slate-700">
          {item.raison.split("; ").map((reason) => (
            <li key={reason}>{reason}</li>
          ))}
        </ul>
      </div>

      <div>
        <p className="text-sm font-semibold">{item.relance ? "Dernier message du prospect, resté sans suite" : "Message du prospect"}</p>
        <p className="mt-1 rounded-xl bg-slate-100 p-3 break-words whitespace-pre-wrap">{item.dernier_message}</p>
      </div>

      <div>
        <p className="text-sm font-semibold">Réponse proposée</p>
        <div className="mt-1 rounded-xl border border-slate-200 p-3">
          {empty ? (
            <p className="text-sm text-slate-600">L’agent n’a rien proposé : rédigez la réponse ou donnez-lui une consigne.</p>
          ) : (
            <Cited text={item.reponse_proposee} citations={item.citations} />
          )}
        </div>
      </div>

      {mode === "modifie" && (
        <form
          className="space-y-2"
          onSubmit={(e) => {
            e.preventDefault();
            void decide({ decision: "modifie", texte: draft });
          }}
        >
          <label className="block text-sm font-semibold">
            Texte à envoyer
            <textarea
              autoFocus
              required
              rows={8}
              maxLength={4000}
              value={draft}
              onChange={(e) => setDraft(e.target.value)}
              className="mt-1 w-full rounded-xl border border-slate-300 p-3 font-normal"
            />
          </label>
          <div className="flex flex-wrap gap-2">
            <button type="submit" className="btn-primary" disabled={busy || !draft.trim()}>
              Envoyer ma version
            </button>
            <button type="button" className="btn-secondary" onClick={() => setMode(null)}>
              Annuler
            </button>
          </div>
        </form>
      )}

      {mode === "rejete" && (
        <form
          className="space-y-2"
          onSubmit={(e) => {
            e.preventDefault();
            void decide({ decision: "rejete", consigne: instruction });
          }}
        >
          <label className="block text-sm font-semibold">
            Consigne pour l’agent
            <textarea
              autoFocus
              required
              rows={3}
              maxLength={1000}
              value={instruction}
              onChange={(e) => setInstruction(e.target.value)}
              placeholder="Ex. : plus court, proposez le retrait en boutique."
              className="mt-1 w-full rounded-xl border border-slate-300 p-3 font-normal placeholder:text-slate-500"
            />
          </label>
          <div className="flex flex-wrap gap-2">
            <button type="submit" className="btn-danger" disabled={busy || !instruction.trim()}>
              Rejeter et redemander
            </button>
            <button type="button" className="btn-secondary" onClick={() => setMode(null)}>
              Annuler
            </button>
          </div>
        </form>
      )}

      {error && (
        <p role="alert" className="alert">
          {error}
        </p>
      )}

      {!mode && (
        <div className="flex flex-wrap items-center gap-2">
          {!empty && (
            <button type="button" className="btn-primary" disabled={busy} onClick={() => void decide({ decision: "approuve" })}>
              Approuver
            </button>
          )}
          <button
            type="button"
            className="btn-secondary"
            disabled={busy}
            onClick={() => {
              setDraft(item.reponse_proposee);
              setMode("modifie");
            }}
          >
            {empty ? "Rédiger la réponse" : "Modifier puis approuver"}
          </button>
          <button type="button" className="btn text-red-800 hover:bg-red-50" disabled={busy} onClick={() => setMode("rejete")}>
            Rejeter avec consigne
          </button>
          {item.relance && (
            <button type="button" className="btn-secondary" disabled={busy} onClick={() => void decide({ decision: "abandonne" })}>
              Ne pas relancer
            </button>
          )}
          <span className="ml-auto flex gap-4 text-sm font-semibold text-brand-700">
            <Link className="underline" href={`/c/${slug}/prospects/${item.prospect_id}`}>
              Fiche
            </Link>
            {item.run_id && (
              <Link className="underline" href={`/c/${slug}/runs/${item.run_id}`}>
                Trace
              </Link>
            )}
          </span>
        </div>
      )}
    </li>
  );
}

function Queue({ slug }: { slug: string }) {
  const approvals = usePoll<Approval[]>(`/approvals?collection=${slug}`, EVERY);
  const running = usePoll<Run[]>(`/runs?collection=${slug}&statut=en_cours`, EVERY);
  const failed = usePoll<Run[]>(`/runs?collection=${slug}&statut=erreur`, EVERY);
  const [problem, setProblem] = useState("");
  const broken = failed.data?.filter((r) => r.relancable) ?? [];

  async function relaunch(run: Run) {
    setProblem("");
    try {
      await api(`/runs/${run.id}/relancer`, { method: "POST" });
    } catch (e) {
      setProblem(message(e));
    }
    changed();
  }

  return (
    <Page title="À valider" intro="Rien ne part sans votre accord pour ces réponses." error={approvals.error || problem}>
      <p role="status" className="animate-pulse text-sm font-medium text-brand-700 empty:hidden">
        {running.data?.length ? "L’agent prépare une réponse…" : ""}
      </p>

      {broken.length > 0 && (
        <section aria-labelledby="failed-title" className="space-y-2">
          <h3 id="failed-title" className="text-lg font-bold">
            Tours en erreur ({broken.length})
          </h3>
          <ul className="space-y-2">
            {broken.map((run) => (
              <li key={run.id} className="alert flex flex-wrap items-center gap-3">
                <span className="mr-auto min-w-0 break-words">
                  Tour n° {run.id}, {when(run.debut)} : {run.raison_arret}
                </span>
                <Link className="font-semibold underline" href={`/c/${slug}/runs/${run.id}`}>
                  Trace
                </Link>
                <button type="button" className="btn-secondary" onClick={() => void relaunch(run)}>
                  Relancer
                </button>
              </li>
            ))}
          </ul>
        </section>
      )}

      {!approvals.data ? (
        !approvals.error && <Loading />
      ) : approvals.data.length === 0 ? (
        <p className="card p-10 text-center text-sm text-slate-600">Aucune réponse en attente.</p>
      ) : (
        <ul className="space-y-4">
          {approvals.data.map((item) => (
            <Card key={item.id} slug={slug} item={item} />
          ))}
        </ul>
      )}
    </Page>
  );
}

export default function ValidationsPage() {
  const { slug } = useParams<{ slug: string }>();
  return <Shell slug={slug}>{() => <Queue key={slug} slug={slug} />}</Shell>;
}
