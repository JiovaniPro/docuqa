import { ArrowDown, ArrowRight, Package, RotateCcw, ShieldCheck } from "lucide-react";
import type { Metadata } from "next";
import { ChatWidget } from "@/components/ChatWidget";
import { AskButton } from "@/components/shop/AskButton";
import { Tag, Tin } from "@/components/shop/Art";
import { Photo } from "@/components/shop/Photo";
import { Assistant, DemoBanner, Footer, Nav, Rows } from "@/components/shop/Shared";
import { PHOTOS, type Photo as Shot } from "@/lib/credits";
import { SHOPS, THEMES } from "@/lib/vitrine";
import "../shop.css";

const SLUG = "ecommerce-demo";
const shop = SHOPS[SLUG];

export const metadata: Metadata = { title: `${shop.nom} (entreprise fictive)`, description: shop.accroche };

const COLLECTIONS = [
  { shot: PHOTOS.cord_dos, name: "Sacs à dos et besaces", text: "Coton ciré et coton biologique, pour tous les jours.", span: "lg:col-span-5 lg:row-span-2", height: 1125, ratio: "aspect-[4/5] lg:aspect-auto lg:h-full" },
  { shot: PHOTOS.cord_duffel, name: "Week-end", text: "Le grand format, poche à chaussures séparée.", span: "lg:col-span-7", height: 506, ratio: "aspect-[4/3] sm:aspect-video" },
  { shot: PHOTOS.cord_sentier, name: "En chemin", text: "Gourde, trousse, plaid : ce qui voyage avec vous.", span: "lg:col-span-7", height: 506, ratio: "aspect-[4/3] sm:aspect-video" },
];

type Product = { shot?: Shot; name: string; price: string; badge: string; text: string; swatches?: [string, string][]; ask: string };
const PRODUCTS: Product[] = [
  { shot: PHOTOS.cord_brume, name: "Sac à dos Brume 22 L", price: "89 €", badge: "Garantie atelier 5 ans", text: "Coton ciré, fond en cuir, ordinateur jusqu’à 15 pouces.", swatches: [["ardoise", "#55606a"], ["kaki", "#6b6b45"], ["ocre", "#c8892f"]], ask: "Le sac à dos Brume est-il disponible en ocre ?" },
  { shot: PHOTOS.cord_rivage, name: "Besace Rivage", price: "64 €", badge: "Coton biologique", text: "9 litres, 520 g, bandoulière réglable.", swatches: [["écru", "#ddd3bd"], ["marine", "#24344f"]], ask: "La besace Rivage existe-t-elle en marine ?" },
  { shot: PHOTOS.cord_grandlarge, name: "Sac week-end Grand Large 45 L", price: "135 €", badge: "Grand format", text: "Coton ciré, poche à chaussures, bandoulière amovible.", ask: "Le sac Grand Large passe-t-il en bagage cabine ?" },
  { shot: PHOTOS.cord_sillage, name: "Gourde Sillage 750 ml", price: "24 €", badge: "Chaud 12 h, froid 24 h", text: "Acier inoxydable à double paroi.", ask: "La gourde Sillage passe-t-elle au lave-vaisselle ?" },
  { shot: PHOTOS.cord_vigie, name: "Plaid de voyage Vigie", price: "119 €", badge: "Tissé en France", text: "100 % laine, 130 x 170 cm, 900 g.", ask: "Comment laver le plaid Vigie ?" },
  { shot: PHOTOS.cord_escale, name: "Trousse de toilette Escale", price: "29 €", badge: "Initiales brodées, 8 €", text: "Coton ciré, doublure imperméable.", ask: "Peut-on broder des initiales sur la trousse Escale ?" },
  { name: "Baume d’entretien", price: "12 €", badge: "Pour le coton ciré", text: "100 ml à la cire d’abeille, de quoi recirer environ deux sacs.", ask: "Comment entretenir un sac en coton ciré ?" },
];

const ASSURANCES = [
  { Icon: Package, title: "Offerte dès 75 €", text: "En Colissimo et point relais, en France métropolitaine." },
  { Icon: RotateCcw, title: "30 jours pour changer d’avis", text: "4,90 € déduits pour un remboursement ; échange et avoir sans frais." },
  { Icon: ShieldCheck, title: "Coutures garanties 5 ans", text: "Sur les sacs, hors usure normale de la toile." },
];

export default function Cordelune() {
  return (
    <div
      id="haut"
      className="shop shop-cordelune"
      style={{ "--title": "var(--font-archivo)", "--body": "var(--font-archivo)" } as React.CSSProperties}
    >
      <DemoBanner />
      <Nav
        name="Cordelune"
        mark={<Tag className="accent-text size-7" />}
        links={[["collections", "Collections"], ["boutique", "Boutique"], ["livraison", "Livraison"], ["entreprises", "Entreprises"], ["horaires", "Horaires"]]}
      />
      <main>
        <div className="hero flex min-h-[min(46rem,90svh)] items-end px-4 pt-14 pb-24 sm:px-8 sm:py-20">
          <Photo shot={PHOTOS.cord_hero} width={1600} height={1100} sizes="(max-width: 640px) 62vw, 100vw" hero />
          <div className="mx-auto w-full max-w-7xl">
            <h1>
              <span className="rise block text-lg sm:text-xl">Atelier Cordelune</span>
              <span className="rise rise-2 mt-3 block max-w-3xl text-[clamp(2.4rem,7.4vw,5.4rem)] leading-[0.98] text-balance">Partez léger, revenez loin.</span>
            </h1>
            <p className="rise rise-2 mt-5 max-w-lg text-lg leading-8 text-white">
              Sacs et accessoires de voyage en coton ciré, coton biologique et laine. Coutures et fermetures des sacs garanties 5 ans.
            </p>
            <div className="rise rise-3 mt-8 flex flex-wrap gap-3">
              <a href="#boutique" className="cta">
                Voir la boutique
                <ArrowDown aria-hidden="true" className="size-4" />
              </a>
              <AskButton question="Quel sac me conseillez-vous pour un week-end en avion ?" label="Demander conseil" className="cta-ghost text-white" />
            </div>
          </div>
        </div>

        <section id="collections" aria-labelledby="collections-title" className="px-4 py-20 sm:px-8 sm:py-28">
          <div className="mx-auto max-w-7xl">
            <h2 id="collections-title" className="reveal text-4xl leading-tight sm:text-5xl">
              Les collections
            </h2>
            <ul className="mt-10 grid gap-5 lg:grid-cols-12">
              {COLLECTIONS.map((c) => (
                <li key={c.name} className={`zoom-host reveal ${c.span}`}>
                  <a href="#boutique" className="relative block h-full overflow-hidden rounded-2xl">
                    <Photo shot={c.shot} width={900} height={c.height} sizes="(max-width: 1024px) 100vw, 58vw" className={`zoom ${c.ratio}`} />
                    <span className="absolute inset-x-0 bottom-0 bg-gradient-to-t from-black/90 via-black/65 to-transparent p-5 pt-16 text-white sm:p-7 sm:pt-20">
                      <span className="display flex items-center gap-3 text-2xl">
                        {c.name}
                        <ArrowRight aria-hidden="true" className="size-5 shrink-0" />
                      </span>
                      <span className="mt-1 block text-sm">{c.text}</span>
                    </span>
                  </a>
                </li>
              ))}
            </ul>
          </div>
        </section>

        <section id="boutique" aria-labelledby="shop-title" className="bg-white px-4 py-20 sm:px-8 sm:py-28">
          <div className="mx-auto max-w-7xl">
            <h2 id="shop-title" className="reveal text-4xl leading-tight sm:text-5xl">
              La boutique
            </h2>
            <p className="reveal mt-4 max-w-xl leading-7">{shop.notesProduits}</p>
            <ul className="mt-12 grid gap-x-5 gap-y-12 sm:grid-cols-2 lg:grid-cols-4">
              {PRODUCTS.map((p, i) => (
                <li key={p.name} className={`zoom-host reveal flex flex-col ${i === 0 ? "sm:col-span-2 lg:row-span-2" : ""}`}>
                  <div className={`relative ${i === 0 ? "lg:flex-1" : ""}`}>
                    {p.shot ? (
                      <Photo
                        shot={p.shot}
                        width={i === 0 ? 900 : 480}
                        height={i === 0 ? 1080 : 600}
                        sizes={i === 0 ? "(max-width: 1024px) 100vw, 50vw" : "(max-width: 640px) 100vw, (max-width: 1024px) 50vw, 25vw"}
                        className={`zoom rounded-2xl ${i === 0 ? "aspect-[5/6] lg:absolute lg:inset-0 lg:aspect-auto" : "aspect-[4/5]"}`}
                      />
                    ) : (
                      <div className="grid aspect-[4/5] place-items-center rounded-2xl bg-[var(--color-brand-100)] text-[var(--accent)]">
                        <Tin className="float w-3/4" />
                      </div>
                    )}
                    <p className="absolute top-3 left-3 rounded-full bg-white px-3 py-1 text-xs font-bold text-[var(--head)] shadow-soft">{p.badge}</p>
                  </div>
                  <div className="mt-4 flex items-baseline justify-between gap-3">
                    <h3 className="text-base font-bold">{p.name}</h3>
                    <p className="shrink-0 font-bold">{p.price}</p>
                  </div>
                  <p className="mt-1 text-sm leading-6">{p.text}</p>
                  {p.swatches && (
                    <ul aria-label="Coloris" className="mt-2 flex flex-wrap gap-3 text-xs font-semibold">
                      {p.swatches.map(([name, color]) => (
                        <li key={name} className="flex items-center gap-1.5">
                          <span aria-hidden="true" className="size-4 rounded-full ring-1 ring-black/20" style={{ background: color }} />
                          {name}
                        </li>
                      ))}
                    </ul>
                  )}
                  <AskButton question={p.ask} label="Poser la question" className="ask self-start" />
                </li>
              ))}
              <li className="reveal on-dark flex flex-col items-start justify-center gap-5 rounded-2xl bg-[var(--head)] p-8 text-white sm:col-span-2">
                <Tag className="float size-16 text-[var(--glow)]" />
                <p className="display text-2xl leading-tight sm:text-3xl">Un doute entre deux sacs ?</p>
                <p className="max-w-sm text-sm leading-6 text-white/85">Dites-nous votre usage : l’assistant compare avec nos fiches produits.</p>
                <AskButton question="J’hésite entre le sac à dos Brume et la besace Rivage : quelles différences ?" label="Comparer avec l’assistant" className="cta" />
              </li>
            </ul>
          </div>
        </section>

        <section id="livraison" aria-labelledby="delivery-title" className="px-4 py-20 sm:px-8 sm:py-28">
          <div className="mx-auto grid max-w-7xl gap-14 lg:grid-cols-[1fr_1.2fr]">
            <div className="reveal">
              <h2 id="delivery-title" className="text-4xl leading-tight sm:text-5xl">
                Livraison et retours
              </h2>
              <p className="mt-6 leading-7">{shop.livraison.intro}</p>
              <ul className="mt-8 grid gap-6">
                {ASSURANCES.map(({ Icon, title, text }) => (
                  <li key={title} className="flex gap-4">
                    <span className="grid size-12 shrink-0 place-items-center rounded-full bg-[var(--color-brand-100)] text-[var(--accent)]">
                      <Icon aria-hidden="true" className="size-5" />
                    </span>
                    <p className="text-sm leading-6">
                      <strong className="block text-base">{title}</strong>
                      {text}
                    </p>
                  </li>
                ))}
              </ul>
            </div>
            <div className="reveal rounded-3xl bg-white p-6 shadow-soft sm:p-10">
              <Rows rows={shop.livraison.lignes} />
              {shop.livraison.notes.map((n) => (
                <p key={n} className="mt-3 text-sm leading-6">
                  {n}
                </p>
              ))}
              <AskButton question="En combien de temps livrez-vous en Belgique ?" label="Poser une question sur la livraison" className="ask mt-3" />
            </div>
          </div>
        </section>

        <section id="entreprises" aria-labelledby="business-title" className="px-4 pb-20 sm:px-8 sm:pb-28">
          <div className="reveal relative mx-auto max-w-7xl overflow-hidden rounded-[2rem] bg-[var(--glow)] px-6 py-14 text-[#231305] sm:px-14 sm:py-20">
            <Tag className="float pointer-events-none absolute -right-8 -bottom-10 size-64 opacity-25 sm:size-96" />
            <h2 id="business-title" className="relative max-w-3xl text-3xl leading-tight text-[#231305] sm:text-5xl">
              Commandes entreprises dès 25 articles : sur devis
            </h2>
            <p className="relative mt-5 max-w-xl text-lg leading-8">
              À partir de 25 articles identiques, votre demande est étudiée sur devis, avec une remise de 15 %. L’équipe relit chaque
              proposition elle-même.
            </p>
            <AskButton question="Nous voulons 30 sacs à dos Brume pour notre équipe : comment obtenir un devis ?" label="Préparer notre demande" className="cta-solid relative mt-8" />
          </div>
        </section>

        <Assistant
          questions={["Quels sont les délais en point relais ?", "Comment retourner un article ?", "Peut-on avoir un devis pour 40 gourdes ?"]}
          example={{ ask: "Livrez-vous en Suisse ?", reply: "Oui, au tarif unique de 9,90 €, en 4 à 7 jours ouvrés. Les droits de douane éventuels sont à votre charge.", source: "CGV.pdf, page 2" }}
        />

        <div className="mx-auto grid max-w-7xl gap-16 px-4 py-20 sm:px-8 sm:py-28 lg:grid-cols-2">
          <section id="horaires" aria-labelledby="hours-title" className="reveal">
            <h2 id="hours-title" className="text-3xl sm:text-4xl">
              {shop.horaires.titre}
            </h2>
            <div className="mt-6">
              <Rows rows={shop.horaires.lignes} />
            </div>
            {shop.horaires.notes.map((n) => (
              <p key={n} className="mt-2 text-sm">
                {n}
              </p>
            ))}
          </section>
          <section id="contact" aria-labelledby="contact-title" className="reveal">
            <h2 id="contact-title" className="text-3xl sm:text-4xl">
              Nous joindre
            </h2>
            <div className="mt-6">
              <Rows rows={shop.contact} />
            </div>
            <p className="mt-2 text-sm">Pas de boutique physique : nous vendons uniquement en ligne.</p>
          </section>
        </div>
      </main>
      <Footer name={shop.nom} />
      <ChatWidget slug={SLUG} company={shop.nom} theme={THEMES[SLUG]} suggestions={["Livrez-vous en Belgique ?", "Quels sont les délais de retour ?"]} />
    </div>
  );
}
