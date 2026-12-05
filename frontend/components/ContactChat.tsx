"use client";

// La conversation d'un prospect, utilisée par la page contact et par le widget des vitrines.
import { useEffect, useId, useRef, useState } from "react";
import { Cited } from "@/components/Agent";
import { Backstage } from "@/components/Backstage";
import { Icon } from "@/components/Icons";
import { ApiError, message } from "@/lib/api";
import { contactApi, type Conversation, saveTalk, useTalk } from "@/lib/contact";

const POLL_MS = 2500;
const WAITING = "Votre demande a été transmise, réponse sous peu.";

export function ContactChat({
  slug,
  company,
  accent,
  compact = false,
  active = true,
  prefill,
  suggestions = [],
}: {
  slug: string;
  company?: string;
  accent: string;
  /** Dans le widget : messages défilants, saisie fixée en bas. */
  compact?: boolean;
  /** Faux quand le widget est fermé : on ne relit plus la conversation. */
  active?: boolean;
  /** Question proposée par la page : écrite dans le champ, jamais envoyée d'office. */
  prefill?: { text: string; id: number };
  suggestions?: string[];
}) {
  const talk = useTalk(slug);
  const field = useId();
  const scroller = useRef<HTMLDivElement>(null);
  const [view, setView] = useState<Conversation & { id: number }>();
  const [attempt, setAttempt] = useState(0);
  const [text, setText] = useState("");
  const [applied, setApplied] = useState(0);
  if (prefill && prefill.id !== applied) {
    // Ajustement pendant le rendu : la voie recommandée par React, plutôt qu'un effet.
    setApplied(prefill.id);
    setText(prefill.text);
  }
  const [trap, setTrap] = useState("");
  const [sending, setSending] = useState(false);
  const [error, setError] = useState("");
  const [notice, setNotice] = useState("");
  const [copied, setCopied] = useState(false);

  const shown = talk && view?.id === talk.id ? view : undefined;
  const writing = sending || shown?.statut === "en_cours";
  const count = shown?.messages.length ?? 0;

  // Pas de flux continu : on relit la conversation jusqu'à la réponse ou la mise en attente.
  useEffect(() => {
    if (!talk || !active) return;
    let alive = true;
    let timer: ReturnType<typeof setTimeout>;
    const load = async () => {
      clearTimeout(timer);
      try {
        const data = await contactApi<Conversation>(`conversations/${talk.id}`, talk.token);
        if (!alive) return;
        setView({ ...data, id: talk.id });
        setError("");
        if (data.statut === "en_cours") timer = setTimeout(load, POLL_MS);
      } catch (e) {
        if (!alive) return;
        if (e instanceof ApiError && e.status === 404) {
          saveTalk(slug, null);
          setError("Cette conversation n’existe plus. Vous pouvez en commencer une nouvelle.");
          return;
        }
        setError(message(e));
        timer = setTimeout(load, POLL_MS * 2);
      }
    };
    const back = () => void load();
    window.addEventListener("focus", back);
    void load();
    return () => {
      alive = false;
      clearTimeout(timer);
      window.removeEventListener("focus", back);
    };
  }, [slug, talk, attempt, active]);

  // Chargée à la première ouverture : la saisie prend le focus dès qu'elle apparaît.
  useEffect(() => {
    if (!compact) return;
    const frame = requestAnimationFrame(() => document.getElementById(field)?.focus());
    return () => cancelAnimationFrame(frame);
  }, [compact, field]);

  // Dans le widget, le dernier message reste visible.
  useEffect(() => {
    if (active && scroller.current) scroller.current.scrollTop = scroller.current.scrollHeight;
  }, [active, count, writing, error]);

  async function send(event?: React.FormEvent) {
    event?.preventDefault();
    const body = text.trim();
    if (!body || writing) return;
    setSending(true);
    setError("");
    setNotice("");
    try {
      const sent = await contactApi<{ conversation_id: number; token: string | null; message_attente: string | null }>(
        encodeURIComponent(slug),
        talk?.token,
        { message: body, site_web: trap, ...(talk && { conversation_id: talk.id }) },
      );
      setText("");
      setNotice(sent.message_attente ?? "");
      if (sent.token) saveTalk(slug, { id: sent.conversation_id, token: sent.token });
      else setAttempt((n) => n + 1);
      setView({
        id: sent.conversation_id,
        statut: "en_cours",
        coulisses: shown?.coulisses,
        messages: [...(shown?.messages ?? []), { auteur: "prospect", texte: body, citations: [] }],
      });
    } catch (e) {
      setError(message(e)); // le texte saisi est conservé
    }
    setSending(false);
  }

  const link = talk && !compact && `${window.location.origin}/contact/${slug}#${talk.id}.${talk.token}`;
  const forget = () => {
    saveTalk(slug, null);
    setCopied(false);
  };

  return (
    <div className={compact ? "flex min-h-0 flex-1 flex-col" : "flex flex-1 flex-col gap-4"}>
      <div ref={scroller} className={compact ? "flex min-h-0 flex-1 flex-col gap-3 overflow-y-auto p-4" : "contents"}>
        {compact && !count && (
          <div className="space-y-3">
            <p className="card mr-auto max-w-[92%] rounded-bl-md px-4 py-3 text-sm">
              Bonjour ! Posez votre question sur nos produits, nos horaires ou la livraison.
            </p>
            <ul aria-label="Questions fréquentes" className="flex flex-wrap gap-2">
              {suggestions.map((s) => (
                <li key={s}>
                  <button type="button" className="min-h-9 cursor-pointer rounded-full border border-slate-300 bg-white px-3 text-left text-xs font-semibold hover:border-brand-600" onClick={() => setText(s)}>
                    {s}
                  </button>
                </li>
              ))}
            </ul>
          </div>
        )}
        <ol aria-label="Conversation" aria-live="polite" className="flex flex-col gap-3">
          {shown?.messages.map((m, i) =>
            m.auteur === "prospect" ? (
              <li key={i} className="ml-auto max-w-[85%] rounded-2xl rounded-br-md px-4 py-3 break-words whitespace-pre-wrap text-white" style={{ background: accent }}>
                <span className="sr-only">Vous : </span>
                {m.texte}
              </li>
            ) : (
              <li key={i} className="card mr-auto max-w-[92%] animate-rise rounded-bl-md px-4 py-3">
                <p className="mb-1 text-xs font-bold text-slate-600">{company}</p>
                <Cited text={m.texte} citations={m.citations} chips={compact} />
              </li>
            ),
          )}
        </ol>

        <div role="status" className="empty:hidden">
          {writing ? (
            <p className="card flex items-center gap-3 px-4 py-3 text-sm font-medium">
              <span aria-hidden="true" className="flex gap-1">
                {[0, 150, 300].map((delay) => (
                  <span key={delay} className="size-2 animate-pulse rounded-full bg-brand-700" style={{ animationDelay: `${delay}ms`, animationDuration: "900ms" }} />
                ))}
              </span>
              L’assistant rédige sa réponse…
            </p>
          ) : shown?.statut === "en_attente" ? (
            <div className="card flex animate-rise flex-wrap items-center gap-3 px-4 py-3">
              {compact && (
                <span aria-hidden="true" className="grid size-10 place-items-center rounded-full bg-brand-100 text-brand-900">
                  <Icon name="check" />
                </span>
              )}
              <p className="mr-auto min-w-0 flex-1 text-sm font-medium">
                {compact && <strong className="block">Transmis à l’équipe</strong>}
                {notice || WAITING}
                {compact && <span className="mt-1 block text-xs font-normal text-slate-600">Une personne relit votre demande ; la réponse arrivera ici.</span>}
              </p>
              <button type="button" className="btn-secondary" onClick={() => setAttempt((n) => n + 1)}>
                Actualiser
              </button>
            </div>
          ) : null}
        </div>

        {error && (
          <p role="alert" className="alert">
            {error}
          </p>
        )}
      </div>

      <form onSubmit={send} className={compact ? "space-y-2 border-t border-slate-200 bg-white p-3" : "card mt-auto space-y-3 p-4"}>
        <label htmlFor={field} className={compact ? "sr-only" : "block text-sm font-semibold"}>
          Votre message
        </label>
        <textarea
          id={field}
          rows={compact ? 2 : 3}
          maxLength={2000}
          required
          value={text}
          onChange={(e) => setText(e.target.value)}
          onKeyDown={(e) => {
            if (e.key === "Enter" && !e.shiftKey && !e.nativeEvent.isComposing) void send(e);
          }}
          placeholder="Bonjour, je cherche…"
          // 16 px : en dessous, les mobiles zooment sur le champ.
          className="w-full rounded-xl border border-slate-300 bg-white p-3 text-base placeholder:text-slate-500"
        />
        {/* Champ piège : invisible et hors du parcours clavier ; seuls les robots le remplissent. */}
        <div aria-hidden="true" className="absolute -left-[9999px]">
          <label>
            Site web
            <input name="site_web" tabIndex={-1} autoComplete="off" value={trap} onChange={(e) => setTrap(e.target.value)} />
          </label>
        </div>
        <div className="flex flex-wrap items-center gap-3">
          <p className="mr-auto max-w-md flex-1 text-xs text-slate-600">
            Démonstration : aucun e-mail réel. Votre message est traité par un service d’IA externe, n’y mettez rien de
            confidentiel.
          </p>
          <button type="submit" disabled={writing || !text.trim()} className="btn text-white" style={{ background: accent }}>
            <Icon name="send" className="size-4" />
            Envoyer
          </button>
        </div>
      </form>
      {compact && talk && (
        <div className="flex flex-wrap gap-4 bg-white px-3 pb-3">
          {shown?.coulisses && <Backstage slug={slug} talk={talk} onDecided={() => setAttempt((n) => n + 1)} />}
          <button type="button" className="cursor-pointer py-1 text-xs font-semibold text-slate-700 underline" onClick={forget}>
            Nouvelle conversation
          </button>
        </div>
      )}

      {link && (
        <div className="flex flex-wrap items-center gap-2 text-sm">
          <p className="mr-auto text-slate-600">Gardez ce lien privé pour retrouver votre conversation.</p>
          {shown?.coulisses && talk && <Backstage slug={slug} talk={talk} onDecided={() => setAttempt((n) => n + 1)} />}
          <button type="button" className="btn-secondary" onClick={() => void navigator.clipboard?.writeText(link).then(() => setCopied(true))}>
            <Icon name={copied ? "check" : "copy"} className="size-4" />
            {copied ? "Lien copié" : "Copier mon lien"}
          </button>
          <button type="button" className="btn-secondary" onClick={forget}>
            Nouvelle conversation
          </button>
        </div>
      )}
    </div>
  );
}
