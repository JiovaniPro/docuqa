"use client";

import Link from "next/link";
import { useParams } from "next/navigation";
import { useEffect, useRef, useState } from "react";
import { Answer } from "@/components/Answer";
import { Icon, Mark } from "@/components/Icons";
import { Shell } from "@/components/Shell";
import { readable, SourcePanel } from "@/components/SourcePanel";
import { type Collection, message, type Source, streamChat, type Turn } from "@/lib/api";
import { useDocuments } from "@/lib/documents";

const EXAMPLES: Record<string, string[]> = {
  "boulangerie-demo": [
    "Combien de temps à l'avance faut-il commander une pâtisserie ?",
    "Jusqu'à quelle distance livrez-vous et combien ça coûte ?",
    "Proposez-vous des produits sans gluten ?",
  ],
  "ecommerce-demo": [
    "À partir de quel montant la livraison est-elle offerte ?",
    "Quels frais sont retenus si je renvoie un article ?",
    "Livrez-vous au Japon ?",
  ],
};

type Exchange = {
  question: string;
  answer: string;
  sources: Source[];
  state: "pending" | "done" | "error";
  error?: string;
};

function CopyButton({ text }: { text: string }) {
  const [copied, setCopied] = useState(false);
  // Le presse-papiers n'existe qu'en HTTPS ou sur localhost.
  if (typeof navigator === "undefined" || !navigator.clipboard) return null;
  return (
    <button
      type="button"
      className="btn text-slate-600 hover:bg-slate-100"
      onClick={() => void navigator.clipboard.writeText(text).then(() => setCopied(true))}
    >
      <Icon name={copied ? "check" : "copy"} className="size-4" />
      {copied ? "Copié" : "Copier"}
    </button>
  );
}

function Reply({
  exchange: e,
  onCite,
  onRetry,
}: {
  exchange: Exchange;
  onCite: (source: Source) => void;
  onRetry?: () => void;
}) {
  // Seules les sources réellement citées sont listées sous la réponse.
  const used = e.sources.filter((s) => e.answer.includes(`[${s.n}]`) || e.answer.includes(`【${s.n}】`));
  return (
    <div className="flex gap-3">
      <span className="card mt-1 hidden size-10 shrink-0 place-items-center rounded-xl sm:grid">
        <Mark className="w-6" />
      </span>
      <div className="card min-w-0 flex-1 space-y-4 p-4 sm:p-5" aria-busy={e.state === "pending"}>
        <p className="text-xs font-semibold tracking-wider text-slate-600 uppercase">Assistant · réponse générée par IA</p>
        {e.answer && <Answer text={e.answer} sources={e.sources} onCite={onCite} />}
        {e.state === "pending" && (
          <p className="flex items-center gap-3 text-sm text-slate-600">
            <span aria-hidden="true" className="flex gap-1">
              {[0, 150, 300].map((delay) => (
                <span key={delay} className="size-2 animate-pulse rounded-full bg-brand-500" style={{ animationDelay: `${delay}ms` }} />
              ))}
            </span>
            {e.answer ? "Rédaction…" : "Recherche dans les documents…"}
          </p>
        )}
        {e.state === "error" && (
          <div role="alert" className="alert flex flex-wrap items-center gap-x-3 gap-y-1">
            <Icon name="alert" className="size-4" />
            <span className="min-w-48 flex-1">{e.error}</span>
            {onRetry && (
              <button type="button" className="cursor-pointer font-semibold underline" onClick={onRetry}>
                Reprendre la question
              </button>
            )}
          </div>
        )}
        {used.length > 0 && (
          <div className="border-t border-slate-100 pt-4">
            <ul aria-label="Sources citées" className="grid gap-2 sm:grid-cols-2">
              {used.map((s) => (
                <li key={s.n}>
                  <button
                    type="button"
                    onClick={() => onCite(s)}
                    className="flex h-full w-full cursor-pointer gap-3 rounded-xl border border-slate-200 bg-slate-50 p-3 text-left transition-colors hover:border-brand-300 hover:bg-brand-50"
                  >
                    <span className="grid size-6 shrink-0 place-items-center rounded-lg bg-ink text-xs font-bold text-white">
                      {s.n}
                    </span>
                    <span className="min-w-0">
                      <span className="block text-sm font-semibold break-all text-slate-900">
                        {s.document}, p. {s.page}
                      </span>
                      <span className="mt-0.5 line-clamp-2 text-xs break-words text-slate-600">{/^[a-zà-ÿ0-9]/.test(s.excerpt) && "… "}
                        {readable(s.excerpt)}
                      </span>
                    </span>
                  </button>
                </li>
              ))}
            </ul>
          </div>
        )}
        {e.state === "done" && (
          <div className="-mb-2 -ml-2">
            <CopyButton text={e.answer} />
          </div>
        )}
      </div>
    </div>
  );
}

/** Espace personnel sans document prêt : on guide vers l'envoi. */
function FirstDocument({ slug, processing }: { slug: string; processing: boolean }) {
  return (
    <section className="animate-rise py-8 text-center md:py-16">
      <span className="card mx-auto grid size-20 place-items-center rounded-3xl shadow-lift">
        <Mark className="w-12" />
      </span>
      <h2 className="mt-5 text-2xl font-bold md:text-3xl">
        {processing ? "Vos documents sont en cours de traitement…" : "Envoyez votre premier document pour commencer"}
      </h2>
      <p className="mx-auto mt-3 max-w-md text-slate-600">
        Vous pourrez ensuite poser vos questions : les réponses viendront uniquement de vos documents.
      </p>
      <Link href={`/c/${slug}/documents`} className="btn-primary mt-6">
        <Icon name="upload" className="size-4" />
        {processing ? "Suivre le traitement" : "Ajouter des documents"}
      </Link>
    </section>
  );
}

function Chat({ collection }: { collection: Collection }) {
  const slug = collection.slug;
  const { docs } = useDocuments(slug, !collection.is_demo);
  // Les démos ont toujours des documents ; un espace neuf n'en a pas.
  const waiting = !collection.is_demo && !docs?.some((d) => d.status === "ready");
  const [exchanges, setExchanges] = useState<Exchange[]>([]);
  const [draft, setDraft] = useState("");
  const [cited, setCited] = useState<Source | null>(null);
  const abort = useRef<AbortController | null>(null);
  const end = useRef<HTMLDivElement>(null);
  const input = useRef<HTMLTextAreaElement>(null);
  const last = exchanges.at(-1);
  const busy = last?.state === "pending";
  const examples = EXAMPLES[slug] ?? [];

  useEffect(() => () => abort.current?.abort(), []);
  useEffect(() => {
    if (exchanges.length) end.current?.scrollIntoView({ block: "end" });
  }, [exchanges]);

  async function ask(text: string) {
    const question = text.trim();
    if (!question || busy || waiting) return;
    // Mémoire courte : les 6 derniers messages des échanges réussis.
    const history = exchanges
      .filter((e) => e.state === "done")
      .flatMap((e): Turn[] => [
        { role: "user", content: e.question },
        { role: "assistant", content: e.answer.slice(0, 8000) },
      ])
      .slice(-6);
    const controller = new AbortController();
    abort.current = controller;
    const index = exchanges.length;
    const update = (change: (e: Exchange) => Partial<Exchange>) => {
      if (!controller.signal.aborted)
        setExchanges((all) => all.map((e, i) => (i === index ? { ...e, ...change(e) } : e)));
    };
    setExchanges((all) => [...all, { question, answer: "", sources: [], state: "pending" }]);
    setDraft("");
    try {
      await streamChat(
        slug,
        { question, history },
        (name, data) => {
          if (name === "sources") update(() => ({ sources: data as Source[] }));
          else if (name === "token") update((e) => ({ answer: e.answer + data }));
          else if (name === "error") update(() => ({ state: "error", error: data as string }));
          else if (name === "done") update(() => ({ state: "done" }));
        },
        controller.signal,
      );
    } catch (e) {
      update(() => ({ state: "error", error: message(e) }));
    }
  }

  function reset() {
    abort.current?.abort();
    setExchanges([]);
    setDraft("");
    input.current?.focus();
  }

  return (
    <>
      <div className="flex items-center justify-end gap-3 px-4 pt-2 md:min-h-14 md:justify-between md:border-b md:border-slate-200 md:bg-white md:px-8 md:py-1.5">
        <h2 className="sr-only font-bold md:not-sr-only">Discussion</h2>
        <button type="button" className="btn-secondary" onClick={reset} disabled={exchanges.length === 0}>
          <Icon name="plus" className="size-4" />
          Nouvelle conversation
        </button>
      </div>

      <div className="flex-1 overflow-y-auto">
        <div className="mx-auto max-w-3xl space-y-8 px-4 py-6 md:px-8">
          {waiting && docs && exchanges.length === 0 && (
            <FirstDocument slug={slug} processing={docs.some((d) => d.status === "processing")} />
          )}
          {!waiting && exchanges.length === 0 && (
            <section className="animate-rise py-4 text-center md:py-12">
              <span className="card mx-auto grid size-20 place-items-center rounded-3xl shadow-lift">
                <Mark className="w-12" />
              </span>
              <h2 className="mt-5 text-2xl font-bold md:text-3xl">Que voulez-vous savoir ?</h2>
              <p className="mx-auto mt-3 max-w-md text-slate-600">
                Les réponses viennent uniquement des documents de cette collection. Cliquez sur un numéro de source
                pour la vérifier.
              </p>
              {examples.length > 0 && (
                <ul aria-label="Questions d’exemple" className="mt-8 grid gap-3 text-left md:grid-cols-3">
                  {examples.map((q) => (
                    <li key={q}>
                      <button
                        type="button"
                        onClick={() => void ask(q)}
                        className="card-link group flex h-full w-full items-center justify-between gap-3 p-4 text-left text-sm font-medium md:flex-col md:items-start"
                      >
                        {q}
                        <Icon name="arrow" className="size-4 text-brand-600 transition-transform group-hover:translate-x-1" />
                      </button>
                    </li>
                  ))}
                </ul>
              )}
            </section>
          )}
          {exchanges.map((e, i) => (
            <article key={i} className="animate-rise space-y-4">
              <h3 className="ml-auto w-fit max-w-[85%] rounded-2xl rounded-br-md bg-ink px-4 py-2.5 font-medium break-words whitespace-pre-wrap text-white shadow-soft">
                <span className="sr-only">Votre question : </span>
                {e.question}
              </h3>
              <Reply
                exchange={e}
                onCite={setCited}
                onRetry={
                  i === exchanges.length - 1
                    ? () => {
                        setDraft(e.question);
                        setExchanges(exchanges.slice(0, -1));
                        input.current?.focus();
                      }
                    : undefined
                }
              />
            </article>
          ))}
          <div ref={end} />
        </div>
      </div>

      {/* Annonce aux lecteurs d'écran la réponse complète, pas chaque morceau. */}
      <p role="status" className="sr-only">
        {busy ? "Réponse en cours" : last?.state === "done" ? last.answer : ""}
      </p>

      <form
        className="mx-auto w-full max-w-3xl px-4 pt-2 pb-3 md:px-8 md:pb-5"
        onSubmit={(e) => {
          e.preventDefault();
          void ask(draft);
        }}
      >
        <label htmlFor="question" className="sr-only">
          Votre question
        </label>
        <div className="card flex items-end gap-2 p-2 shadow-lift focus-within:border-brand-600 focus-within:ring-2 focus-within:ring-brand-200">
          <textarea
            id="question"
            ref={input}
            rows={1}
            maxLength={1000}
            value={draft}
            onChange={(e) => setDraft(e.target.value)}
            onKeyDown={(e) => {
              if (e.key === "Enter" && !e.shiftKey && !e.nativeEvent.isComposing) {
                e.preventDefault();
                void ask(draft);
              }
            }}
            placeholder="Posez votre question…"
            className="field-sizing-content max-h-40 min-h-11 min-w-0 flex-1 resize-none bg-transparent px-3 py-2.5 outline-none placeholder:text-slate-500"
          />
          <button type="submit" aria-label="Envoyer" className="btn-primary size-11 px-0" disabled={busy || waiting || !draft.trim()}>
            <Icon name="send" />
          </button>
        </div>
        <p className="mt-2 hidden text-center text-xs text-slate-600 sm:block">
          Entrée pour envoyer, Maj + Entrée pour aller à la ligne. Vérifiez les points importants dans les sources.
        </p>
      </form>
      {cited && <SourcePanel source={cited} onClose={() => setCited(null)} />}
    </>
  );
}

export default function ChatPage() {
  const { slug } = useParams<{ slug: string }>();
  return (
    <Shell slug={slug}>{(collection) => <Chat key={slug} collection={collection} />}</Shell>
  );
}
