"use client";

import Link from "next/link";
import { usePathname, useRouter } from "next/navigation";
import { useEffect } from "react";
import { Brand, Icon, type IconName } from "@/components/Icons";
import { type Approval, type Run, usePoll } from "@/lib/agent";
import { type Collection, setCode, useCode, useCollections } from "@/lib/api";
import { formatDate } from "@/lib/spaces";

/** Cadre d'une collection : barre latérale (en-tête sur mobile). Renvoie à l'accueil sans code. */
export function Shell({ slug, children }: { slug: string; children: (collection: Collection) => React.ReactNode }) {
  const router = useRouter();
  const path = usePathname();
  const code = useCode();
  const { collections, error, retry } = useCollections(code);
  const collection = collections?.find((c) => c.slug === slug);

  useEffect(() => {
    if (code === "") router.replace("/");
  }, [code, router]);

  // Compteur visible : réponses à valider et tours en erreur à relancer.
  const approvals = usePoll<Approval[]>(collection ? `/approvals?collection=${slug}` : null, 15000);
  const failed = usePoll<Run[]>(collection ? `/runs?collection=${slug}&statut=erreur` : null, 15000);
  const todo = (approvals.data?.length ?? 0) + (failed.data?.filter((r) => r.relancable).length ?? 0);

  const tabs: { href: string; label: string; icon: IconName; count?: number }[] = [
    { href: `/c/${slug}`, label: "Discussion", icon: "chat" },
    { href: `/c/${slug}/documents`, label: "Documents", icon: "file" },
    { href: `/c/${slug}/prospects`, label: "Prospects", icon: "users" },
    { href: `/c/${slug}/validations`, label: "À valider", icon: "inbox", count: todo },
    { href: `/c/${slug}/agent`, label: "Agent", icon: "settings" },
  ];
  const active = (href: string) => (href === `/c/${slug}` ? path === href : path.startsWith(href));

  return (
    <div className="flex h-dvh flex-col md:flex-row">
      <header className="on-dark grid grid-cols-[1fr_auto] items-center gap-x-3 gap-y-3 bg-ink px-4 pt-3 pb-2 text-slate-300 md:flex md:w-72 md:shrink-0 md:flex-col md:items-stretch md:gap-6 md:p-5">
        <div className="hidden text-white md:block">
          <Brand />
        </div>
        <div className="min-w-0 md:rounded-2xl md:border md:border-white/10 md:bg-white/5 md:p-4">
          <Link
            href="/"
            className="inline-flex items-center gap-1.5 text-xs font-semibold text-brand-300 hover:text-white"
          >
            <Icon name="back" className="size-3.5" />
            Collections
          </Link>
          <h1 className="mt-1 text-sm leading-snug font-semibold break-words text-white md:text-base">
            {collection?.name ?? "DocuQA"}
          </h1>
          {collection?.expires_at && (
            <p className="mt-1 text-xs">Espace privé · expire le {formatDate(collection.expires_at)}</p>
          )}
        </div>
        <button
          type="button"
          className="btn self-start text-slate-300 hover:bg-white/10 hover:text-white md:order-last md:mt-auto md:justify-start md:self-stretch"
          onClick={() => setCode("")}
        >
          <Icon name="logout" />
          <span className="sr-only md:not-sr-only">Se déconnecter</span>
        </button>
        {/* Sur mobile, cinq colonnes : aucun onglet, ni le compteur, ne sort de l’écran. */}
        <nav aria-label="Sections" className="col-span-2 grid grid-cols-5 gap-0.5 md:flex md:flex-col md:gap-1">
          {tabs.map((tab) => (
            <Link
              key={tab.href}
              href={tab.href}
              aria-current={active(tab.href) ? "page" : undefined}
              className="relative flex min-h-13 min-w-0 flex-col items-center justify-center gap-1 rounded-xl text-[0.68rem] font-semibold whitespace-nowrap transition-colors duration-200 hover:bg-white/10 hover:text-white aria-[current=page]:bg-brand-500 aria-[current=page]:text-ink md:min-h-11 md:flex-row md:justify-start md:gap-2.5 md:px-3 md:text-sm"
            >
              <Icon name={tab.icon} />
              {tab.label}
              {!!tab.count && (
                <span className="absolute top-0.5 right-1 grid h-5 min-w-5 place-items-center rounded-full bg-amber-300 px-1 text-xs font-bold text-slate-950 md:static md:ml-auto md:h-6 md:min-w-6">
                  {tab.count}
                  <span className="sr-only"> à traiter</span>
                </span>
              )}
            </Link>
          ))}
        </nav>
      </header>
      <main className="flex min-h-0 min-w-0 flex-1 flex-col">
        {collection ? (
          children(collection)
        ) : (
          <div className="mx-auto w-full max-w-3xl p-4 md:p-10">
            {error ? (
              <div role="alert" className="alert">
                {error}{" "}
                <button type="button" className="cursor-pointer font-semibold underline" onClick={retry}>
                  Réessayer
                </button>
              </div>
            ) : collections ? (
              <p role="alert" className="alert">
                {slug.startsWith("esp-")
                  ? "Espace introuvable : lien incomplet, espace supprimé ou expiré."
                  : "Cette collection n’existe pas."}{" "}
                <Link href="/" className="font-semibold underline">
                  Choisir une collection
                </Link>
              </p>
            ) : (
              <p role="status" className="text-sm text-slate-600">
                Chargement…
              </p>
            )}
          </div>
        )}
      </main>
    </div>
  );
}
