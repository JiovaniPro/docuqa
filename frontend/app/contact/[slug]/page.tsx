"use client";

import { useParams } from "next/navigation";
import { useEffect, useState } from "react";
import { ContactChat } from "@/components/ContactChat";
import { Icon } from "@/components/Icons";
import { message } from "@/lib/api";
import { contactApi, saveTalk } from "@/lib/contact";
import { DEFAULT_THEME, THEMES } from "@/lib/vitrine";

export default function ContactPage() {
  const { slug } = useParams<{ slug: string }>();
  const theme = THEMES[slug] ?? DEFAULT_THEME;
  const [company, setCompany] = useState<{ nom?: string; error?: string }>({});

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
          <ContactChat key={slug} slug={slug} company={company.nom} accent={theme.accent} />
        )}
      </main>
    </div>
  );
}
