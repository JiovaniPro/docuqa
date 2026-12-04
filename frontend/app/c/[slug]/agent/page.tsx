"use client";

import { useParams } from "next/navigation";
import { useState } from "react";
import { Loading, Page } from "@/components/Agent";
import { Icon } from "@/components/Icons";
import { Shell } from "@/components/Shell";
import { type Profile, usePoll } from "@/lib/agent";
import { api, type Collection, message } from "@/lib/api";

const input = "mt-1 w-full rounded-xl border border-slate-300 bg-white p-3 font-normal disabled:bg-slate-100";

function Form({ slug, initial, readOnly }: { slug: string; initial: Profile; readOnly: boolean }) {
  const [profile, setProfile] = useState(initial);
  const [subjects, setSubjects] = useState(initial.sujets_sensibles.join("\n"));
  const [status, setStatus] = useState("");
  const [error, setError] = useState("");
  const [saving, setSaving] = useState(false);
  const set = <K extends keyof Profile>(key: K, value: Profile[K]) => {
    setProfile((p) => ({ ...p, [key]: value }));
    setStatus("");
  };
  const auto = profile.mode_envoi === "auto_si_sur";

  async function save(event: React.FormEvent) {
    event.preventDefault();
    setSaving(true);
    setError("");
    setStatus("");
    try {
      await api(`/agent-profiles/${encodeURIComponent(slug)}`, {
        method: "PUT",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          ...profile,
          sujets_sensibles: subjects.split("\n").map((s) => s.trim()).filter(Boolean),
        }),
      });
      setStatus("Profil enregistré.");
    } catch (e) {
      setError(message(e));
    }
    setSaving(false);
  }

  const number = (key: "seuil_quantite_chaud" | "delai_relance_jours" | "max_relances", label: string, min: number, max: number) => (
    <label className="block text-sm font-semibold">
      {label}
      <input
        type="number"
        required
        min={min}
        max={max}
        value={Number.isNaN(profile[key]) ? "" : profile[key]}
        onChange={(e) => set(key, e.target.valueAsNumber)}
        className={input}
      />
    </label>
  );

  return (
    <form onSubmit={save} className="space-y-5">
      <fieldset disabled={readOnly} className="card space-y-4 p-4 sm:p-5">
        <legend className="sr-only">Profil de l’agent</legend>
        <label className="block text-sm font-semibold">
          Nom de l’entreprise
          <input required maxLength={80} value={profile.nom} onChange={(e) => set("nom", e.target.value)} className={input} />
        </label>
        <label className="block text-sm font-semibold">
          Signature
          <input maxLength={200} value={profile.signature} onChange={(e) => set("signature", e.target.value)} className={input} />
        </label>
        <label className="block text-sm font-semibold">
          Ton
          <select value={profile.ton} onChange={(e) => set("ton", e.target.value as Profile["ton"])} className={input}>
            <option value="vous">Vouvoiement</option>
            <option value="tu">Tutoiement</option>
          </select>
        </label>
        <label className="block text-sm font-semibold">
          Indications pour relever les critères
          <textarea rows={4} maxLength={2000} value={profile.grille} onChange={(e) => set("grille", e.target.value)} className={input} />
        </label>
        {number("seuil_quantite_chaud", "Prospect chaud à partir de (unités ou personnes)", 1, 1000000)}
        <label className="block text-sm font-semibold">
          Sujets sensibles, un par ligne
          <textarea rows={4} value={subjects} onChange={(e) => (setSubjects(e.target.value), setStatus(""))} className={input} />
        </label>
        <div className="grid gap-4 sm:grid-cols-2">
          {number("delai_relance_jours", "Relancer après (jours sans réponse)", 1, 30)}
          {number("max_relances", "Nombre maximal de relances", 0, 5)}
        </div>
      </fieldset>

      <fieldset disabled={readOnly} className="card space-y-3 p-4 sm:p-5">
        <legend className="float-left mb-1 w-full text-lg font-bold">Mode d’envoi</legend>
        <label className="clear-both flex gap-3 rounded-xl border border-slate-200 p-3">
          <input
            type="radio"
            name="mode"
            className="mt-1 size-4 accent-brand-600"
            checked={!auto}
            onChange={() => set("mode_envoi", "validation_toujours")}
          />
          <span>
            <span className="block font-semibold">Validation toujours</span>
            <span className="text-sm text-slate-600">Chaque réponse attend votre accord.</span>
          </span>
        </label>
        <div className="rounded-xl border border-slate-200 p-3">
          <label className="flex gap-3">
            <input
              type="radio"
              name="mode"
              className="mt-1 size-4 accent-brand-600"
              checked={auto}
              aria-describedby={auto ? "auto-warning" : undefined}
              onChange={() => set("mode_envoi", "auto_si_sur")}
            />
            <span>
              <span className="block font-semibold">Envoi automatique si c’est sûr</span>
              <span className="text-sm text-slate-600">
                Les réponses sourcées et sans sujet sensible partent seules.
              </span>
            </span>
          </label>
          {auto && (
            <p id="auto-warning" role="alert" className="mt-3 flex gap-2 rounded-xl border border-amber-300 bg-amber-50 p-3 text-sm font-semibold text-amber-950">
              <Icon name="alert" className="mt-0.5 size-4" />
              <span>
                Toute personne ayant le lien de la page contact pourra recevoir des extraits des documents sans validation.
              </span>
            </p>
          )}
        </div>
      </fieldset>

      {error && (
        <p role="alert" className="alert">
          {error}
        </p>
      )}
      <div className="flex flex-wrap items-center gap-3">
        {!readOnly && (
          <button type="submit" className="btn-primary" disabled={saving}>
            Enregistrer le profil
          </button>
        )}
        <p role="status" className="text-sm font-semibold text-brand-700">
          {status}
        </p>
      </div>
    </form>
  );
}

function Agent({ collection }: { collection: Collection }) {
  const { data, error } = usePoll<Profile>(`/agent-profiles/${encodeURIComponent(collection.slug)}`);
  return (
    <Page title="Profil de l’agent" intro="Comment l’agent se présente, qualifie et envoie." error={error}>
      {collection.is_demo && (
        <p className="card flex items-center gap-3 p-4 text-sm">
          <Icon name="shield" className="size-5 text-brand-700" />
          Collection de démonstration : le profil est en lecture seule.
        </p>
      )}
      {data ? <Form slug={collection.slug} initial={data} readOnly={collection.is_demo} /> : !error && <Loading />}
    </Page>
  );
}

export default function AgentPage() {
  const { slug } = useParams<{ slug: string }>();
  return <Shell slug={slug}>{(collection) => <Agent key={slug} collection={collection} />}</Shell>;
}
