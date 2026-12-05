import type { Metadata } from "next";
import Link from "next/link";
import { PHOTOS } from "@/lib/credits";

export const metadata: Metadata = { title: "Crédits photos — vitrines de démonstration" };

export default function Credits() {
  return (
    <main className="mx-auto max-w-3xl px-4 py-12">
      <h1 className="text-3xl font-bold">Crédits photos</h1>
      <p className="mt-3 leading-7">
        Les vitrines présentent des entreprises fictives. Les photos viennent d’Unsplash, sous{" "}
        <a className="font-semibold text-brand-700 underline" href="https://unsplash.com/license">
          licence Unsplash
        </a>{" "}
        ; ce sont des illustrations, pas de vrais produits de ces entreprises.
      </p>
      <ul className="card mt-8 divide-y divide-slate-100">
        {Object.values(PHOTOS).map((p) => (
          <li key={p.id} className="p-4">
            <a className="font-semibold text-brand-700 underline" href={p.page}>
              {p.alt}
            </a>
            <span className="block text-sm text-slate-600">Photo de {p.author} sur Unsplash</span>
          </li>
        ))}
      </ul>
      <p className="mt-8 flex flex-wrap gap-4 font-semibold text-brand-700">
        <Link className="underline" href="/demo/boulangerie-demo" prefetch={false}>
          Vitrine boulangerie
        </Link>
        <Link className="underline" href="/demo/ecommerce-demo" prefetch={false}>
          Vitrine boutique en ligne
        </Link>
      </p>
    </main>
  );
}
