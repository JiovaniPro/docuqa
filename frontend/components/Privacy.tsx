"use client";

import { useEffect, useState } from "react";
import { Icon } from "@/components/Icons";
import { api } from "@/lib/api";

/** Durée de vie des espaces, lue sur le serveur pour que le texte reste vrai si elle change. */
function useTtlDays() {
  const [days, setDays] = useState(7);
  useEffect(() => {
    api("/limits")
      .then((r) => r.json())
      .then((limits) => setDays(limits.ttl_days))
      .catch(() => {});
  }, []);
  return days;
}

/** Avertissement de confidentialité, avec la case à cocher tant qu'il n'est pas accepté. */
export function PrivacyWarning({
  accepted,
  onChange,
}: {
  accepted?: boolean;
  onChange?: (accepted: boolean) => void;
}) {
  const days = useTtlDays();
  return (
    <div className="rounded-2xl border border-amber-300 bg-amber-50 p-4 text-sm text-amber-950">
      <p className="flex gap-3">
        <Icon name="alert" className="mt-0.5 size-5" />
        <span>
          <strong className="block">Avant d’envoyer un document</strong>
          Cette démo utilise l’offre gratuite de Google Gemini, qui peut utiliser les données envoyées. N’envoyez aucun
          document confidentiel, personnel ou sensible. Votre espace est supprimé automatiquement après {days} jours.
          <span className="mt-1 block text-xs">En secours, des extraits peuvent aussi être traités par Groq.</span>
        </span>
      </p>
      {onChange && (
        <label className="mt-3 flex min-h-11 cursor-pointer items-center gap-3 font-semibold">
          <input
            type="checkbox"
            required
            checked={accepted}
            onChange={(e) => onChange(e.target.checked)}
            className="size-5 shrink-0 accent-ink"
          />
          J’ai compris et j’accepte
        </label>
      )}
    </div>
  );
}
