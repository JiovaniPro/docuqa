import { useCallback, useEffect, useState } from "react";
import { api, type Doc, message } from "@/lib/api";

const POLL_MS = 2000;

/** Documents d'une collection, redemandés tant que l'un d'eux est en cours de traitement. */
export function useDocuments(slug: string, enabled: boolean) {
  const [docs, setDocs] = useState<Doc[]>();
  const [loadError, setLoadError] = useState("");
  const base = `/collections/${encodeURIComponent(slug)}/documents`;

  const refresh = useCallback(
    () =>
      api(base)
        .then((r) => r.json())
        .then((list: Doc[]) => {
          setDocs(list);
          setLoadError("");
        })
        .catch((e) => setLoadError(message(e))),
    [base],
  );

  useEffect(() => {
    if (enabled) void refresh();
  }, [enabled, refresh]);

  const processing = docs?.some((d) => d.status === "processing");
  useEffect(() => {
    if (!processing) return;
    const timer = setInterval(refresh, POLL_MS);
    return () => clearInterval(timer);
  }, [processing, refresh]);

  return { docs, loadError, refresh, base };
}
