import { ArrowUpRight, MessagesSquare, Quote, ShieldCheck } from "lucide-react";
import Link from "next/link";
import { AskButton } from "@/components/shop/AskButton";
import { PhotoFallback } from "@/components/shop/PhotoFallback";

export const REPO = "https://github.com/JiovaniPro/docuqa";

export function DemoBanner() {
  return (
    <aside aria-label="Avertissement" className="banner flex flex-wrap items-center justify-center gap-x-3 px-4 py-1 text-center text-xs">
      <PhotoFallback />
      <span>Entreprise fictive — démonstration d’un agent IA</span>
      <a href={REPO} target="_blank" rel="noreferrer" className="inline-flex min-h-6 items-center gap-1 font-bold underline underline-offset-2">
        Code sur GitHub
        <ArrowUpRight aria-hidden="true" className="size-3.5" />
      </a>
    </aside>
  );
}

export function Nav({ name, mark, links }: { name: string; mark: React.ReactNode; links: [id: string, label: string][] }) {
  return (
    <header className="topbar on-dark">
      <div className="mx-auto flex max-w-7xl flex-wrap items-center gap-x-6 px-4 sm:px-8">
        <a href="#haut" className="wordmark flex min-h-14 items-center gap-2">
          {mark}
          {name}
        </a>
        <nav aria-label="Rubriques" className="-mx-2 ml-auto max-w-full overflow-x-auto">
          <ul className="flex">
            {links.map(([id, label]) => (
              <li key={id}>
                <a href={`#${id}`} className="navlink inline-flex min-h-11 items-center px-3 text-sm font-semibold whitespace-nowrap">
                  {label}
                </a>
              </li>
            ))}
          </ul>
        </nav>
      </div>
    </header>
  );
}

const PROMISES = [
  { Icon: Quote, title: "Il cite ses sources", text: "Chaque information renvoie au passage exact de nos documents, d’un clic." },
  { Icon: ShieldCheck, title: "Il sait passer la main", text: "Devis, réclamation, allergie : la demande part à l’équipe, qui valide la réponse." },
  { Icon: MessagesSquare, title: "Il reprend où vous étiez", text: "Fermez la page, revenez : votre conversation vous attend dans ce navigateur." },
];

export function Assistant({ questions, example }: { questions: string[]; example: { ask: string; reply: string; source: string } }) {
  return (
    <section id="assistant" aria-labelledby="assistant-title" className="assistant on-dark scroll-mt-4 px-4 py-20 sm:px-8 sm:py-28">
      <div className="mx-auto grid max-w-7xl items-center gap-14 lg:grid-cols-[1.1fr_1fr]">
        <div className="reveal">
          <h2 id="assistant-title" className="display text-4xl leading-[1.05] text-white sm:text-5xl">
            Une question ? Notre assistant répond en citant nos documents,
            <span className="accent-text"> et passe la main à l’équipe pour les demandes sensibles.</span>
          </h2>
          <p className="mt-6 max-w-xl text-white/85">Essayez avec l’une de ces questions : elle s’inscrit dans la discussion, vous décidez de l’envoyer.</p>
          <ul className="mt-5 flex flex-col items-start gap-2">
            {questions.map((q) => (
              <li key={q}>
                <AskButton question={q} className="chip" />
              </li>
            ))}
          </ul>
        </div>
        <div>
          <figure className="reveal mx-auto max-w-md rounded-3xl bg-white p-5 text-slate-800 shadow-2xl">
            <figcaption className="text-xs font-bold text-slate-600">Exemple de réponse</figcaption>
            <p className="bubble-me mt-4 ml-auto w-fit max-w-[85%] rounded-2xl rounded-br-md px-4 py-3 text-sm text-white">{example.ask}</p>
            <p className="mt-3 w-fit max-w-[92%] rounded-2xl rounded-bl-md bg-slate-100 px-4 py-3 text-sm leading-6">{example.reply}</p>
            <p className="source-chip mt-3 inline-flex items-center gap-2 rounded-full px-3 py-1 text-xs font-bold">
              <Quote aria-hidden="true" className="size-3.5" />
              {example.source}
            </p>
          </figure>
          <ul className="mx-auto mt-8 grid max-w-md gap-5">
            {PROMISES.map(({ Icon, title, text }) => (
              <li key={title} className="reveal flex gap-4">
                <Icon aria-hidden="true" className="accent-text mt-1 size-5 shrink-0" />
                <p className="text-sm text-white/85">
                  <strong className="block text-base text-white">{title}</strong>
                  {text}
                </p>
              </li>
            ))}
          </ul>
        </div>
      </div>
    </section>
  );
}

export function Rows({ rows }: { rows: [label: string, value: string][] }) {
  return (
    <dl className="rows">
      {rows.map(([label, value]) => (
        <div key={label} className="grid gap-1 py-4 sm:grid-cols-[13rem_1fr] sm:gap-4">
          <dt className="font-bold">{label}</dt>
          <dd className="break-words">{value}</dd>
        </div>
      ))}
    </dl>
  );
}

export function Footer({ name, children }: { name: string; children?: React.ReactNode }) {
  return (
    // Marge basse : la bulle de discussion ne masque pas les derniers liens.
    <footer className="footer on-dark px-4 pt-14 pb-28 sm:px-8">
      <div className="mx-auto flex max-w-7xl flex-wrap items-end justify-between gap-8">
        <div>
          <p className="display text-3xl text-white">{name}</p>
          <p className="mt-3 max-w-md text-sm text-white/80">
            Entreprise fictive, créée pour la démonstration de DocuQA. Aucun achat n’est possible, aucun e-mail n’est envoyé.
          </p>
          {children}
        </div>
        <ul className="flex gap-6 text-sm font-semibold text-white">
          <li>
            <Link href="/demo/credits" prefetch={false} className="inline-flex min-h-11 items-center underline underline-offset-4">
              Crédits photos
            </Link>
          </li>
          <li>
            <a href={REPO} target="_blank" rel="noreferrer" className="inline-flex min-h-11 items-center underline underline-offset-4">
              Code sur GitHub
            </a>
          </li>
        </ul>
      </div>
    </footer>
  );
}
