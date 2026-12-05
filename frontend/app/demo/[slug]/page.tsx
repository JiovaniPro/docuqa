import type { Metadata } from "next";
import { notFound } from "next/navigation";
import { ChatWidget } from "@/components/ChatWidget";
import { Icon } from "@/components/Icons";
import { SHOPS, THEMES } from "@/lib/vitrine";

// Vitrine d'une entreprise fictive : page statique, sans panier, paiement ni compte.
export const dynamicParams = false; // toute autre adresse : 404
export const generateStaticParams = () => Object.keys(SHOPS).map((slug) => ({ slug }));

type Props = { params: Promise<{ slug: string }> };

export async function generateMetadata({ params }: Props): Promise<Metadata> {
  const shop = SHOPS[(await params).slug];
  return shop ? { title: `${shop.nom} (entreprise fictive)`, description: shop.accroche } : {};
}

const SECTIONS = [
  ["presentation", "Présentation"],
  ["produits", "Produits"],
  ["horaires", "Horaires"],
  ["livraison", "Livraison"],
  ["contact", "Contact"],
] as const;

function Section({ id, title, children }: { id: string; title: string; children: React.ReactNode }) {
  return (
    <section id={id} aria-labelledby={`${id}-title`} className="scroll-mt-4 space-y-4">
      <h2 id={`${id}-title`} className="text-2xl font-bold">
        {title}
      </h2>
      {children}
    </section>
  );
}

function Lines({ lines, notes = [] }: { lines: [string, string][]; notes?: string[] }) {
  return (
    <div className="card p-5">
      <dl className="divide-y divide-slate-100">
        {lines.map(([label, value]) => (
          <div key={label} className="grid gap-1 py-3 first:pt-0 last:pb-0 sm:grid-cols-[14rem_1fr] sm:gap-4">
            <dt className="font-semibold">{label}</dt>
            <dd className="break-words">{value}</dd>
          </div>
        ))}
      </dl>
      {notes.map((note) => (
        <p key={note} className="mt-3 text-sm text-slate-600">
          {note}
        </p>
      ))}
    </div>
  );
}

export default async function ShopPage({ params }: Props) {
  const { slug } = await params;
  const shop = SHOPS[slug];
  if (!shop) notFound();
  const theme = THEMES[slug];

  return (
    <div className="min-h-dvh" style={{ background: theme.page }}>
      <header className="on-dark px-4 py-10 text-white sm:py-16" style={{ background: theme.head }}>
        <div className="mx-auto max-w-4xl">
          <span className="grid size-14 place-items-center rounded-2xl bg-white/15">
            <Icon name="store" className="size-7" />
          </span>
          <h1 className="mt-5 text-3xl font-extrabold text-balance text-white sm:text-5xl">{shop.nom}</h1>
          <p className="mt-3 text-lg text-white/90">{shop.accroche}</p>
          <nav aria-label="Rubriques" className="mt-6">
            <ul className="flex flex-wrap gap-2">
              {SECTIONS.map(([id, label]) => (
                <li key={id}>
                  <a href={`#${id}`} className="inline-flex min-h-11 items-center rounded-xl bg-white/10 px-4 text-sm font-semibold hover:bg-white/20">
                    {label}
                  </a>
                </li>
              ))}
            </ul>
          </nav>
        </div>
      </header>

      <main className="mx-auto max-w-4xl space-y-12 px-4 py-10">
        <Section id="presentation" title="Présentation">
          {shop.presentation.map((text) => (
            <p key={text} className="max-w-2xl leading-7">
              {text}
            </p>
          ))}
        </Section>

        <Section id="produits" title="Nos produits">
          {shop.produits.map((group) => (
            <div key={group.titre} className="space-y-3">
              <h3 className="text-lg font-bold">{group.titre}</h3>
              <ul className="grid gap-3 sm:grid-cols-2">
                {group.articles.map((item) => (
                  <li key={item.nom} className="card flex flex-col gap-1 p-4">
                    <h4 className="font-bold text-slate-900">{item.nom}</h4>
                    <p className="flex-1 text-sm text-slate-600">{item.detail}</p>
                    <p className="mt-2 font-semibold" style={{ color: theme.accent }}>
                      {item.prix}
                    </p>
                  </li>
                ))}
              </ul>
            </div>
          ))}
          <p className="text-sm text-slate-600">{shop.notesProduits}</p>
        </Section>

        <Section id="horaires" title={shop.horaires.titre}>
          <Lines lines={shop.horaires.lignes} notes={shop.horaires.notes} />
        </Section>

        <Section id="livraison" title="Zone de livraison">
          <p className="max-w-2xl leading-7">{shop.livraison.intro}</p>
          <Lines lines={shop.livraison.lignes} notes={shop.livraison.notes} />
        </Section>

        <Section id="contact" title="Contact">
          <Lines lines={shop.contact} />
        </Section>
      </main>

      {/* Marge basse : la bulle de discussion ne masque pas la fin de page. */}
      <footer className="border-t border-slate-200 px-4 pt-6 pb-28 text-center text-sm text-slate-600">
        Entreprise fictive, créée pour la démonstration de DocuQA. Aucun achat n’est possible.
      </footer>

      <ChatWidget slug={slug} company={shop.nom} theme={theme} />
    </div>
  );
}
