"use client";

import { useRouter } from "next/navigation";
import { useState } from "react";
import { Icon } from "@/components/Icons";
import { api, type Collection, message } from "@/lib/api";
import { formatDate, removeSpace, type Space } from "@/lib/spaces";

/** Lien privé, date d'expiration et suppression d'un espace personnel. */
export function SpaceCard({ collection, space }: { collection: Collection; space: Space }) {
  const router = useRouter();
  const [copied, setCopied] = useState(false);
  const [confirming, setConfirming] = useState(false);
  const [error, setError] = useState("");
  // Fragment (#) : le navigateur ne l'envoie jamais au serveur, le jeton n'entre dans aucun journal.
  const link = `${window.location.origin}/espace/${space.id}#${space.token}`;

  async function remove() {
    try {
      await api(`/workspaces/${space.id}`, { method: "DELETE" });
      router.push("/");
      removeSpace(space.id);
    } catch (e) {
      setError(message(e));
      setConfirming(false);
    }
  }

  return (
    <section aria-labelledby="space-title" className="card space-y-3 p-4 sm:p-5">
      <h3 id="space-title" className="font-bold">
        Votre lien privé
      </h3>
      <p className="text-sm font-medium text-slate-700">Conservez ce lien : sans lui, vous perdez l’accès à votre espace.</p>
      <div className="flex flex-wrap gap-2">
        <input
          readOnly
          value={link}
          aria-label="Lien privé de votre espace"
          onFocus={(e) => e.target.select()}
          className="min-h-11 min-w-0 flex-1 basis-56 rounded-xl border border-slate-300 bg-slate-50 px-3 text-sm"
        />
        <button
          type="button"
          className="btn-primary"
          // Hors HTTPS et localhost, le presse-papiers n'existe pas : le champ reste sélectionnable.
          onClick={() => void navigator.clipboard?.writeText(link).then(() => setCopied(true))}
        >
          <Icon name={copied ? "check" : "copy"} className="size-4" />
          {copied ? "Copié" : "Copier le lien"}
        </button>
      </div>
      <p className="text-sm text-slate-600">
        Toute personne qui a ce lien (et le code d’accès) peut ouvrir votre espace.
        {collection.expires_at && ` Suppression automatique le ${formatDate(collection.expires_at)}.`}
      </p>
      {error && (
        <p role="alert" className="alert">
          {error}
        </p>
      )}
      {confirming ? (
        <div
          role="group"
          aria-label="Confirmation de suppression de l’espace"
          className="flex flex-wrap items-center gap-2 rounded-xl border border-red-200 bg-red-50 p-3"
        >
          <p className="mr-auto text-sm font-medium text-red-900">
            Effacer définitivement cet espace et tous ses documents ?
          </p>
          <button type="button" className="btn-secondary" autoFocus onClick={() => setConfirming(false)}>
            Annuler
          </button>
          <button type="button" className="btn-danger" onClick={() => void remove()}>
            Oui, tout supprimer
          </button>
        </div>
      ) : (
        <button type="button" className="btn text-red-700 hover:bg-red-50" onClick={() => setConfirming(true)}>
          <Icon name="trash" className="size-4" />
          Supprimer mon espace
        </button>
      )}
    </section>
  );
}
