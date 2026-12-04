"use client";

import Link from "next/link";
import { useState } from "react";
import { Brand, Icon, type IconName } from "@/components/Icons";
import { api, ApiError, message, setCode, useCode, useCollections } from "@/lib/api";

const PROMISES: { icon: IconName; title: string; text: string }[] = [
  { icon: "quote", title: "Chaque réponse est sourcée", text: "Document, page et passage exact, en un clic." },
  { icon: "shield", title: "Il sait dire « je ne sais pas »", text: "Rien n’est inventé hors de vos documents." },
  { icon: "upload", title: "Vos documents, tout simplement", text: "PDF, Word, Markdown ou texte, par glisser-déposer." },
];

function CodeForm() {
  const [value, setValue] = useState("");
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);

  async function submit(event: React.FormEvent) {
    event.preventDefault();
    const code = value.trim();
    setError("");
    setBusy(true);
    try {
      // Un en-tête HTTP n'accepte que l'ASCII : tout autre caractère est forcément un code faux.
      if (!/^[\x20-\x7e]+$/.test(code)) throw new ApiError("Code d'accès invalide.", 401);
      await api("/collections", {}, code);
      setCode(code);
    } catch (e) {
      setError(message(e));
      setBusy(false);
    }
  }

  return (
    <div className="animate-rise space-y-6">
      <div>
        <h2 className="text-2xl font-bold">Accéder à la démonstration</h2>
        <p className="mt-2 text-slate-600">Saisissez le code d’accès qui vous a été communiqué.</p>
      </div>
      <form onSubmit={submit} className="card space-y-4 p-6">
        <div>
          <label htmlFor="code" className="block text-sm font-semibold">
            Code d’accès
          </label>
          <input
            id="code"
            type="password"
            autoComplete="off"
            required
            value={value}
            onChange={(e) => setValue(e.target.value)}
            aria-invalid={error ? true : undefined}
            aria-describedby={error ? "code-error" : undefined}
            className="mt-2 block min-h-12 w-full rounded-xl border border-slate-300 bg-white px-4 text-base aria-invalid:border-red-500"
          />
        </div>
        {error && (
          <p id="code-error" role="alert" className="alert flex items-center gap-2">
            <Icon name="alert" className="size-4" />
            {error}
          </p>
        )}
        <button type="submit" className="btn-primary min-h-12 w-full" disabled={busy}>
          {busy ? "Vérification…" : "Entrer"}
          {!busy && <Icon name="arrow" className="size-4" />}
        </button>
      </form>
    </div>
  );
}

function CollectionList({ code }: { code: string }) {
  const { collections, error, retry } = useCollections(code);

  return (
    <section aria-labelledby="choose" className="animate-rise space-y-5">
      <div>
        <h2 id="choose" className="text-2xl font-bold">
          Choisissez une collection
        </h2>
        <p className="mt-2 text-slate-600">Chaque collection est une base documentaire indépendante.</p>
      </div>
      {error ? (
        <div role="alert" className="alert">
          {error}{" "}
          <button type="button" className="cursor-pointer font-semibold underline" onClick={retry}>
            Réessayer
          </button>
        </div>
      ) : !collections ? (
        <div role="status" className="space-y-3">
          <span className="sr-only">Chargement des collections…</span>
          {[0, 1].map((i) => (
            <div key={i} className="card h-20 animate-pulse bg-slate-100" />
          ))}
        </div>
      ) : collections.length === 0 ? (
        <p className="card p-6 text-sm text-slate-600">Aucune collection pour le moment.</p>
      ) : (
        <ul className="space-y-3">
          {collections.map((c) => (
            <li key={c.slug}>
              <Link href={`/c/${c.slug}`} className="card-link group flex items-center gap-4 p-4">
                <span className="grid size-12 shrink-0 place-items-center rounded-xl bg-brand-50 text-brand-700">
                  <Icon name="store" className="size-6" />
                </span>
                <span className="min-w-0 flex-1 font-semibold break-words text-slate-900">{c.name}</span>
                <Icon name="arrow" className="size-5 text-brand-600 transition-transform group-hover:translate-x-1" />
              </Link>
            </li>
          ))}
        </ul>
      )}
      <button type="button" className="btn-secondary" onClick={() => setCode("")}>
        <Icon name="logout" className="size-4" />
        Se déconnecter
      </button>
    </section>
  );
}

export default function Home() {
  const code = useCode();
  return (
    <div className="grid min-h-dvh lg:grid-cols-[1.1fr_1fr]">
      <header className="relative flex flex-col justify-between gap-10 overflow-hidden bg-ink px-6 py-8 text-slate-300 lg:px-14 lg:py-12">
        <div
          aria-hidden="true"
          className="pointer-events-none absolute -top-40 -right-32 size-[32rem] rounded-full bg-brand-500/20 blur-3xl"
        />
        <div className="relative text-white">
          <Brand />
        </div>
        <div className="relative max-w-xl">
          <h1 className="text-4xl leading-tight font-extrabold text-white lg:text-5xl">Vos documents répondent.</h1>
          <p className="mt-4 text-lg">
            L’assistant des PME : une question en français, une réponse tirée de vos documents.
          </p>
          <ul className="mt-8 hidden space-y-5 sm:block">
            {PROMISES.map((p) => (
              <li key={p.title} className="flex gap-4">
                <span className="grid size-10 shrink-0 place-items-center rounded-xl border border-white/10 bg-white/5 text-brand-300">
                  <Icon name={p.icon} />
                </span>
                <span>
                  <span className="block font-semibold text-white">{p.title}</span>
                  <span className="block text-sm">{p.text}</span>
                </span>
              </li>
            ))}
          </ul>
        </div>
        <figure className="relative hidden max-w-md rounded-2xl border border-white/10 bg-white/5 p-4 text-sm lg:block">
          <figcaption className="mb-2 text-xs font-semibold tracking-wider text-brand-300 uppercase">
            Exemple de réponse
          </figcaption>
          <p className="font-semibold text-white">À partir de quel montant la livraison est-elle offerte ?</p>
          <p className="mt-2">
            À partir de 75 euros d’achat, hors option express.{" "}
            <span className="rounded-md bg-brand-500 px-1.5 text-xs font-bold text-ink">1</span>
          </p>
          <p className="mt-3 flex items-center gap-2 text-xs">
            <Icon name="file" className="size-4" /> CGV.pdf, page 2
          </p>
        </figure>
      </header>
      <main className="flex flex-col justify-center px-6 py-10 lg:px-14">
        <div className="mx-auto w-full max-w-md">
          {code === undefined ? (
            <p role="status" className="text-sm text-slate-600">
              Chargement…
            </p>
          ) : code ? (
            <CollectionList code={code} />
          ) : (
            <CodeForm />
          )}
          <p className="mt-8 text-xs text-slate-600">Démonstration avec des entreprises et des documents fictifs.</p>
        </div>
      </main>
    </div>
  );
}
