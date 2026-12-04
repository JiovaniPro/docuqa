"use client";

import { useParams } from "next/navigation";
import { useEffect, useState } from "react";
import { Cited } from "@/components/Agent";
import { Icon } from "@/components/Icons";
import { ApiError, message } from "@/lib/api";
import { contactApi, type Conversation, saveTalk, useTalk } from "@/lib/contact";

const POLL_MS = 2500;
const WAITING = "Votre demande a été transmise, réponse sous peu.";
// Couleurs des deux entreprises fictives ; blanc lisible sur chacune. Les espaces gardent celles de DocuQA.
const THEMES: Record<string, { head: string; accent: string; page: string }> = {
  "boulangerie-demo": { head: "#4a2610", accent: "#8a4a14", page: "#fdf7f0" },
  "ecommerce-demo": { head: "#16372b", accent: "#1f6048", page: "#f2f7f4" },
};
const DEFAULT_THEME = { head: "#092c50", accent: "#09665d", page: "#f8fafc" };

export default function ContactPage() {
  const { slug } = useParams<{ slug: string }>();
  const talk = useTalk(slug);
  const theme = THEMES[slug] ?? DEFAULT_THEME;
  const [company, setCompany] = useState<{ nom?: string; error?: string }>({});
  const [view, setView] = useState<Conversation & { id: number }>();
  const [attempt, setAttempt] = useState(0);
  const [text, setText] = useState("");
  const [trap, setTrap] = useState("");
  const [sending, setSending] = useState(false);
  const [error, setError] = useState("");
  const [notice, setNotice] = useState("");
  const [copied, setCopied] = useState(false);

  const shown = talk && view?.id === talk.id ? view : undefined;
  const writing = sending || shown?.statut === "en_cours";

  useEffect(() => {
    contactApi<{ nom: string }>(encodeURIComponent(slug)).then(
      ({ nom }) => setCompany({ nom }),
      (e) => setCompany({ error: message(e) }),
    );
  }, [slug]);

  // Lien privé : /contact/<entreprise>#<numéro>.<jeton>. Le fragment n'est jamais envoyé au serveur.
  useEffect(() => {
    const found = /^#(\d+)\.([\w-]+)$/.exec(window.location.hash);
    if (!found) return;
    saveTalk(slug, { id: Number(found[1]), token: found[2] });
    window.history.replaceState(null, "", window.location.pathname);
  }, [slug]);

  // Pas de flux continu : on relit la conversation jusqu'à la réponse ou la mise en attente.
  useEffect(() => {
    if (!talk) return;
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
  }, [slug, talk, attempt]);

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
        messages: [...(shown?.messages ?? []), { auteur: "prospect", texte: body, citations: [] }],
      });
    } catch (e) {
      setError(message(e)); // le texte saisi est conservé
    }
    setSending(false);
  }

  const link = talk && `${window.location.origin}/contact/${slug}#${talk.id}.${talk.token}`;

  return (
    <div className="flex min-h-dvh flex-col" style={{ background: theme.page }}>
      <header className="on-dark px-4 py-5 text-white" style={{ background: theme.head }}>
        <div className="mx-auto flex max-w-2xl items-center gap-3">
          <span className="grid size-12 shrink-0 place-items-center rounded-2xl bg-white/15">
            <Icon name="store" className="size-6" />
          </span>
          <div className="min-w-0">
            <h1 className="text-xl font-bold break-words text-white">{company.nom ?? "Contact"}</h1>
            <p className="text-sm text-white/85">Posez votre question, nous vous répondons ici.</p>
          </div>
        </div>
      </header>

      <main className="mx-auto flex w-full max-w-2xl flex-1 flex-col gap-4 px-4 py-6">
        {company.error ? (
          <p role="alert" className="alert">
            {company.error}
          </p>
        ) : (
          <>
            <ol aria-label="Conversation" className="flex flex-col gap-3">
              {shown?.messages.map((m, i) =>
                m.auteur === "prospect" ? (
                  <li key={i} className="ml-auto max-w-[85%] rounded-2xl rounded-br-md px-4 py-3 break-words whitespace-pre-wrap text-white" style={{ background: theme.accent }}>
                    <span className="sr-only">Vous : </span>
                    {m.texte}
                  </li>
                ) : (
                  <li key={i} className="card mr-auto max-w-[92%] animate-rise rounded-bl-md px-4 py-3">
                    <p className="mb-1 text-xs font-bold text-slate-600">{company.nom}</p>
                    <Cited text={m.texte} citations={m.citations} />
                  </li>
                ),
              )}
            </ol>

            <div role="status" className="empty:hidden">
              {writing ? (
                <p className="card flex items-center gap-3 px-4 py-3 text-sm font-medium">
                  <span aria-hidden="true" className="size-4 animate-spin rounded-full border-2 border-slate-500 border-t-transparent" />
                  L’assistant rédige sa réponse…
                </p>
              ) : shown?.statut === "en_attente" ? (
                <div className="card flex flex-wrap items-center gap-3 px-4 py-3">
                  <p className="mr-auto text-sm font-medium">{notice || WAITING}</p>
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

            <form onSubmit={send} className="card mt-auto space-y-3 p-4">
              <label htmlFor="message" className="block text-sm font-semibold">
                Votre message
              </label>
              <textarea
                id="message"
                rows={3}
                maxLength={2000}
                required
                value={text}
                onChange={(e) => setText(e.target.value)}
                onKeyDown={(e) => {
                  if (e.key === "Enter" && !e.shiftKey && !e.nativeEvent.isComposing) void send(e);
                }}
                placeholder="Bonjour, je cherche…"
                className="w-full rounded-xl border border-slate-300 bg-white p-3 placeholder:text-slate-500"
              />
              {/* Champ piège : invisible et hors du parcours clavier ; seuls les robots le remplissent. */}
              <div aria-hidden="true" className="absolute -left-[9999px]">
                <label>
                  Site web
                  <input name="site_web" tabIndex={-1} autoComplete="off" value={trap} onChange={(e) => setTrap(e.target.value)} />
                </label>
              </div>
              <div className="flex flex-wrap items-center gap-3">
                <p className="mr-auto max-w-md text-xs text-slate-600">
                  Démonstration : aucun e-mail réel. Votre message est traité par un service d’IA externe, n’y mettez rien de
                  confidentiel.
                </p>
                <button type="submit" disabled={writing || !text.trim()} className="btn text-white" style={{ background: theme.accent }}>
                  <Icon name="send" className="size-4" />
                  Envoyer
                </button>
              </div>
            </form>

            {link && (
              <div className="flex flex-wrap items-center gap-2 text-sm">
                <p className="mr-auto text-slate-600">Gardez ce lien privé pour retrouver votre conversation.</p>
                <button
                  type="button"
                  className="btn-secondary"
                  onClick={() => void navigator.clipboard?.writeText(link).then(() => setCopied(true))}
                >
                  <Icon name={copied ? "check" : "copy"} className="size-4" />
                  {copied ? "Lien copié" : "Copier mon lien"}
                </button>
                <button
                  type="button"
                  className="btn-secondary"
                  onClick={() => {
                    saveTalk(slug, null);
                    setCopied(false);
                  }}
                >
                  Nouvelle conversation
                </button>
              </div>
            )}
          </>
        )}
      </main>
    </div>
  );
}
