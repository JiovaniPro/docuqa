"use client";

import { useParams, useRouter } from "next/navigation";
import { useEffect } from "react";
import { addSpace } from "@/lib/spaces";

/** Arrivée par un lien privé /espace/<id>#<jeton> : mémorise le jeton et retire-le de l'adresse. */
export default function PrivateLink() {
  const { id } = useParams<{ id: string }>();
  const router = useRouter();

  useEffect(() => {
    const token = window.location.hash.slice(1);
    if (/^[a-z0-9-]{1,60}$/.test(id) && /^[\w-]{20,100}$/.test(token)) addSpace({ id, token, accepted: false });
    // Sans code d'accès, on revient ici après sa saisie.
    if (!sessionStorage.getItem("docuqa-code")) sessionStorage.setItem("docuqa-next", `/c/${id}`);
    router.replace(`/c/${id}`);
  }, [id, router]);

  return (
    <p role="status" className="p-6 text-sm text-slate-600">
      Ouverture de votre espace…
    </p>
  );
}
