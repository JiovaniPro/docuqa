"use client";

import { useRouter } from "next/navigation";
import { useState } from "react";
import { Icon } from "@/components/Icons";
import { PrivacyWarning } from "@/components/Privacy";
import { api, message } from "@/lib/api";
import { addSpace } from "@/lib/spaces";

export function CreateSpace() {
  const router = useRouter();
  const [open, setOpen] = useState(false);
  const [name, setName] = useState("");
  const [accepted, setAccepted] = useState(false);
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);

  async function submit(event: React.FormEvent) {
    event.preventDefault();
    if (!name.trim() || !accepted) return;
    setError("");
    setBusy(true);
    try {
      const response = await api("/workspaces", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ name: name.trim(), accept_terms: accepted }),
      });
      const created: { slug: string; token: string } = await response.json();
      addSpace({ id: created.slug, token: created.token, accepted: true });
      router.push(`/c/${created.slug}/documents`);
    } catch (e) {
      setError(message(e));
      setBusy(false);
    }
  }

  if (!open)
    return (
      <button type="button" className="btn-primary min-h-12 w-full" onClick={() => setOpen(true)}>
        <Icon name="plus" className="size-4" />
        Créer mon espace
      </button>
    );

  return (
    <form onSubmit={submit} aria-label="Créer mon espace" className="card animate-rise space-y-4 p-4 sm:p-5">
      <div>
        <label htmlFor="space-name" className="block text-sm font-semibold">
          Nom de votre espace
        </label>
        <input
          id="space-name"
          autoFocus
          required
          maxLength={60}
          value={name}
          onChange={(e) => setName(e.target.value)}
          placeholder="Ex. Ma boutique"
          className="mt-2 block min-h-12 w-full rounded-xl border border-slate-300 bg-white px-4 placeholder:text-slate-500"
        />
      </div>
      <PrivacyWarning accepted={accepted} onChange={setAccepted} />
      {error && (
        <p role="alert" className="alert">
          {error}
        </p>
      )}
      <div className="flex flex-wrap justify-end gap-2">
        <button type="button" className="btn-secondary" onClick={() => setOpen(false)}>
          Annuler
        </button>
        <button type="submit" className="btn-primary" disabled={busy || !accepted || !name.trim()}>
          {busy ? "Création…" : "Créer l’espace"}
        </button>
      </div>
    </form>
  );
}
