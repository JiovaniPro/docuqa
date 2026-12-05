import { ArrowDown, CalendarDays, MapPin, Phone, TramFront } from "lucide-react";
import type { Metadata } from "next";
import { ChatWidget } from "@/components/ChatWidget";
import { AskButton } from "@/components/shop/AskButton";
import { Radius, Wheat } from "@/components/shop/Art";
import { Photo } from "@/components/shop/Photo";
import { Assistant, DemoBanner, Footer, Nav, Rows } from "@/components/shop/Shared";
import { PHOTOS } from "@/lib/credits";
import { SHOPS, THEMES } from "@/lib/vitrine";
import "../shop.css";

const SLUG = "boulangerie-demo";
const shop = SHOPS[SLUG];

export const metadata: Metadata = { title: `${shop.nom} (entreprise fictive)`, description: shop.accroche };

const STARS = [
  { shot: PHOTOS.boul_baguette, name: "Baguette de tradition", price: "1,35 €", text: "250 g, farine Label Rouge, 24 heures de fermentation au froid.", ask: "À quelle heure sort la dernière fournée de baguettes de tradition ?" },
  { shot: PHOTOS.boul_levain, name: "Pain au levain", price: "6,80 € le kilo", text: "Blé moulu sur meule, 36 heures de fermentation.", ask: "Comment conserver le pain au levain ?" },
  { shot: PHOTOS.boul_croissant, name: "Croissant au beurre", price: "1,25 €", text: "Pur beurre AOP Charentes-Poitou, tourage sur place.", ask: "Peut-on commander des croissants pour une réunion ?" },
  { shot: PHOTOS.boul_chocolatine, name: "Pain au chocolat", price: "1,40 €", text: "Deux barres de chocolat noir à 48 % de cacao.", ask: "Que contient le pain au chocolat ?" },
  { shot: PHOTOS.boul_tarte, name: "Tarte aux pommes", price: "18,50 € pour 6", text: "Pommes du Maine-et-Loire. À commander 48 heures à l’avance.", ask: "Quel délai pour commander une tarte aux pommes ?" },
  { shot: PHOTOS.boul_gateau, name: "Gâteau d’anniversaire", price: "dès 4,50 € la part", text: "8 parts au minimum, prénom offert, 5 jours à l’avance.", ask: "Quels parfums proposez-vous pour un gâteau d’anniversaire ?" },
];
const CARTE: [string, string][] = [
  ["Pain complet, 500 g, farine biologique", "3,20 €"],
  ["Pain aux noix, les vendredis et samedis", "4,60 €"],
  ["Brioche nanterre, 450 g, sur commande en semaine", "7,90 €"],
  ["Paris-Brest pour 6, praliné noisette maison", "27,00 €"],
  ["Pièce montée de choux, dès 20 parts", "5,50 € la part"],
];

export default function Boulangerie() {
  return (
    <div
      id="haut"
      className="shop shop-boulangerie"
      style={{ "--title": "var(--font-title)", "--body": "var(--font-body)" } as React.CSSProperties}
    >
      <DemoBanner />
      <Nav
        name="Le Fournil"
        mark={<Wheat className="accent-text h-8 w-5" />}
        links={[["savoir-faire", "Savoir-faire"], ["produits", "Produits"], ["commandes", "Commandes"], ["horaires", "Horaires"], ["contact", "Contact"]]}
      />
      <main>
        <div className="hero flex min-h-[min(44rem,88svh)] items-end px-4 pt-14 pb-24 sm:px-8 sm:py-20">
          <Photo shot={PHOTOS.boul_hero} width={1600} height={1100} sizes="(max-width: 640px) 62vw, 100vw" hero />
          <div className="mx-auto w-full max-w-7xl">
            <Wheat className="accent-text rise mb-5 h-16 w-10" />
            <h1 className="rise max-w-3xl text-[clamp(2.7rem,8vw,5.6rem)] leading-[0.98] text-balance">Le Fournil des Trois Tilleuls</h1>
            <p className="rise rise-2 mt-5 max-w-xl text-lg leading-8 text-white sm:text-xl">
              Pain au levain, viennoiseries au beurre et pâtisseries sur commande. Boulangerie artisanale à Angers, première
              fournée à 4 h 00.
            </p>
            <div className="rise rise-3 mt-8 flex flex-wrap gap-3">
              <AskButton question="Qu’est-ce que je peux commander pour ce week-end ?" label="Poser ma question" className="cta" />
              <a href="#produits" className="cta-ghost text-white">
                Voir nos produits
                <ArrowDown aria-hidden="true" className="size-4" />
              </a>
            </div>
          </div>
        </div>

        <section id="savoir-faire" aria-labelledby="craft-title" className="grain px-4 py-20 sm:px-8 sm:py-28">
          <div className="mx-auto grid max-w-7xl items-center gap-12 lg:grid-cols-12">
            <div className="reveal lg:col-span-5">
              <h2 id="craft-title" className="text-4xl leading-tight sm:text-5xl">
                Le temps fait la moitié du pain
              </h2>
              <p className="mt-6 max-w-[34rem] text-lg leading-8">
                Notre levain naturel est entretenu à la boulangerie. La miche fermente 36 heures, la baguette de tradition 24 heures
                au froid. Rien ne presse la pâte, et la croûte le dit.
              </p>
              <p className="mt-4 max-w-[34rem] leading-7">
                Le premier samedi après-midi de chaque mois, l’atelier « pain au levain » vous met les mains dans la farine : 55 €
                par personne, 6 participants au maximum, inscription en boutique.
              </p>
              <AskButton question="Comment s’inscrire à l’atelier pain au levain ?" label="Demander une place à l’atelier" className="ask mt-4" />
            </div>
            <div className="grid grid-cols-5 items-start gap-4 lg:col-span-7">
              <Photo shot={PHOTOS.boul_mains} width={640} height={854} sizes="(max-width: 1024px) 58vw, 34vw" className="parallax col-span-3 aspect-[3/4] rounded-t-[999px] rounded-b-3xl shadow-lift" />
              <Photo shot={PHOTOS.boul_etageres} width={440} height={550} sizes="(max-width: 1024px) 38vw, 22vw" className="parallax col-span-2 mt-16 aspect-[4/5] rounded-3xl shadow-lift sm:mt-28" />
            </div>
          </div>
        </section>

        <section id="produits" aria-labelledby="products-title" className="bg-white/60 px-4 py-20 sm:px-8 sm:py-28">
          <div className="mx-auto max-w-7xl">
            <h2 id="products-title" className="reveal text-4xl leading-tight sm:text-5xl">
              Ce qui sort du four
            </h2>
            <p className="reveal mt-4 max-w-xl leading-7">
              Prix en boutique, toutes taxes comprises. Une question sur un produit ? Elle s’écrit toute seule dans la discussion.
            </p>
            <ul className="mt-12 grid gap-x-6 gap-y-12 sm:grid-cols-2 lg:grid-cols-3">
              {STARS.map((p, i) => (
                <li key={p.name} className={`zoom-host reveal ${i % 3 === 1 ? "lg:mt-14" : ""}`}>
                  <Photo shot={p.shot} width={600} height={450} sizes="(max-width: 640px) 100vw, (max-width: 1024px) 50vw, 33vw" className="zoom aspect-[4/3] rounded-[1.75rem]" />
                  <div className="mt-4 flex items-baseline justify-between gap-3">
                    <h3 className="text-xl">{p.name}</h3>
                    <p className="shrink-0 font-bold text-[var(--accent)]">{p.price}</p>
                  </div>
                  <p className="mt-1 leading-7">{p.text}</p>
                  <AskButton question={p.ask} label="Poser la question" className="ask" />
                </li>
              ))}
            </ul>
            <div className="reveal grain mt-16 rounded-[2rem] border border-[var(--color-brand-100)] bg-[var(--page)] p-6 sm:p-10">
              <h3 className="text-2xl">Aussi à la carte</h3>
              <ul className="mt-5 grid gap-x-12 lg:grid-cols-2">
                {CARTE.map(([name, price]) => (
                  <li key={name} className="flex items-baseline gap-3 py-2">
                    <span>{name}</span>
                    <span aria-hidden="true" className="min-w-6 flex-1 border-b border-dotted border-current opacity-30" />
                    <span className="shrink-0 font-bold">{price}</span>
                  </li>
                ))}
              </ul>
              <p className="mt-6 max-w-3xl text-sm leading-6">{shop.notesProduits}</p>
            </div>
          </div>
        </section>

        <section id="commandes" aria-labelledby="events-title" className="on-dark bg-[var(--head)] text-white">
          <div className="mx-auto grid max-w-[90rem] lg:grid-cols-2">
            <Photo shot={PHOTOS.boul_traiteur} width={900} height={900} sizes="(max-width: 1024px) 100vw, 50vw" className="parallax aspect-square lg:aspect-auto lg:h-full" />
            <div className="reveal px-4 py-20 sm:px-12 lg:py-28">
              <h2 id="events-title" className="text-4xl leading-tight text-white sm:text-5xl">
                Entreprises et événements
              </h2>
              <p className="mt-6 max-w-lg text-lg leading-8 text-white/90">Séminaire, mariage, petit-déjeuner d’équipe : les grandes tablées se préparent à l’avance.</p>
              <div className="mt-8 max-w-lg text-white">
                <Rows
                  rows={[
                    ["Plus de 50 personnes", "Commande au moins 7 jours à l’avance"],
                    ["Pièce montée", "5,50 € la part, 20 parts au minimum"],
                    ["Acompte", "30 % pour une commande de plus de 80 €"],
                    ["Professionnels", "Paiement possible sur facture à 30 jours"],
                  ]}
                />
              </div>
              <AskButton question="Nous préparons un petit-déjeuner d’équipe pour 40 personnes : comment commander ?" label="Préparer notre commande" className="cta mt-8" />
            </div>
          </div>
        </section>

        <Assistant
          questions={["Livrez-vous le dimanche ?", "Quel délai pour un gâteau d’anniversaire ?", "Vous faites un prix pour 200 viennoiseries ?"]}
          example={{ ask: "Êtes-vous ouverts le dimanche ?", reply: "Oui, le dimanche nous ouvrons de 7 h 30 à 13 h 00.", source: "horaires-contact.txt, page 1" }}
        />

        <div className="grain">
        <div className="mx-auto grid max-w-7xl gap-16 px-4 py-20 sm:px-8 sm:py-28 lg:grid-cols-2">
          <section id="horaires" aria-labelledby="hours-title" className="reveal">
            <h2 id="hours-title" className="flex items-center gap-3 text-3xl sm:text-4xl">
              <CalendarDays aria-hidden="true" className="size-7 shrink-0 text-[var(--accent)]" />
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
          <section id="livraison" aria-labelledby="delivery-title" className="reveal">
            <h2 id="delivery-title" className="flex items-center gap-3 text-3xl sm:text-4xl">
              <MapPin aria-hidden="true" className="size-7 shrink-0 text-[var(--accent)]" />
              Zone de livraison
            </h2>
            <p className="mt-6 leading-7">{shop.livraison.intro}</p>
            <Radius className="mx-auto my-4 size-60 text-[var(--accent)]" />
            <Rows rows={shop.livraison.lignes} />
            {shop.livraison.notes.map((n) => (
              <p key={n} className="mt-2 text-sm">
                {n}
              </p>
            ))}
            <AskButton question="Livrez-vous à Trélazé samedi matin ?" label="Vérifier mon adresse" className="ask mt-2" />
          </section>
        </div>
        </div>

        <section id="contact" aria-labelledby="contact-title" className="border-t border-[var(--color-brand-100)] px-4 py-20 sm:px-8">
          <div className="reveal mx-auto max-w-7xl">
            <h2 id="contact-title" className="text-3xl sm:text-4xl">
              Passez nous voir
            </h2>
            <div className="mt-6 max-w-3xl">
              <Rows rows={shop.contact} />
            </div>
            <p className="mt-4 flex flex-wrap gap-6 text-sm font-bold">
              <span className="flex items-center gap-2">
                <Phone aria-hidden="true" className="size-4" />
                Commandes en boutique ou par téléphone
              </span>
              <span className="flex items-center gap-2">
                <TramFront aria-hidden="true" className="size-4" />
                Arrêt « Les Tilleuls »
              </span>
            </p>
          </div>
        </section>
      </main>
      <Footer name={shop.nom} />
      <ChatWidget slug={SLUG} company={shop.nom} theme={THEMES[SLUG]} suggestions={["Quels sont vos jours fériés ouverts ?", "Livrez-vous à Angers ?"]} />
    </div>
  );
}
