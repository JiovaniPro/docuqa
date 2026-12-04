import { useEffect, useState, useSyncExternalStore } from "react";
import { spaceTokens, useSpaces } from "@/lib/spaces";

export type Collection = {
  slug: string;
  name: string;
  is_demo: boolean;
  expires_at: string | null;
  max_documents: number | null;
};
export type Doc = {
  id: number;
  filename: string;
  status: "processing" | "ready" | "error";
  error: string | null;
  pages: number | null;
};
export type Source = { n: number; document: string; page: number; excerpt: string; content: string };
export type Turn = { role: "user" | "assistant"; content: string };

export class ApiError extends Error {
  constructor(
    message: string,
    readonly status = 0,
  ) {
    super(message);
  }
}

// --- Code d'accès : gardé en sessionStorage, donc oublié à la fermeture de l'onglet. ---
const KEY = "docuqa-code";
const listeners = new Set<() => void>();

export function setCode(code: string) {
  if (code) sessionStorage.setItem(KEY, code);
  else sessionStorage.removeItem(KEY);
  listeners.forEach((notify) => notify());
}

const subscribe = (notify: () => void) => {
  listeners.add(notify);
  return () => void listeners.delete(notify);
};

/** undefined pendant le rendu serveur, "" si aucun code n'est enregistré. */
export function useCode(): string | undefined {
  return useSyncExternalStore(
    subscribe,
    () => sessionStorage.getItem(KEY) ?? "",
    () => undefined,
  );
}

export async function api(path: string, init: RequestInit = {}, code?: string): Promise<Response> {
  const headers = new Headers(init.headers);
  headers.set("X-Access-Code", code ?? sessionStorage.getItem(KEY) ?? "");
  // Les jetons des espaces connus de ce navigateur : le serveur n'ouvre que ceux qui correspondent.
  const tokens = spaceTokens();
  if (tokens) headers.set("X-Workspace-Token", tokens);
  let response: Response;
  try {
    response = await fetch(`/api${path}`, { ...init, headers });
  } catch (error) {
    if (init.signal?.aborted) throw error;
    throw new ApiError("Serveur injoignable. Vérifiez votre connexion puis réessayez.");
  }
  if (response.ok) return response;
  if (response.status === 401 && code === undefined) setCode(""); // retour à la saisie du code
  const detail = await response.json().then(
    (body) => body.detail,
    () => null,
  );
  throw new ApiError(
    typeof detail === "string" ? detail : "Le serveur a rencontré un problème. Réessayez.",
    response.status,
  );
}

export const message = (error: unknown) =>
  error instanceof ApiError ? error.message : "Une erreur inattendue est survenue.";

export function useCollections(code: string | undefined) {
  const [collections, setCollections] = useState<Collection[]>();
  const [error, setError] = useState("");
  const [attempt, setAttempt] = useState(0);
  const spaces = useSpaces();
  useEffect(() => {
    if (!code) return;
    api("/collections")
      .then((r) => r.json())
      .then((list) => {
        setCollections(list);
        setError("");
      })
      .catch((e) => setError(message(e)));
  }, [code, attempt, spaces]);
  return { collections, error, retry: () => setAttempt((n) => n + 1) };
}

/** Lit le flux SSE de /chat. EventSource ne sait faire que des GET : on lit le corps à la main. */
export async function streamChat(
  slug: string,
  body: { question: string; history: Turn[] },
  onEvent: (name: string, data: unknown) => void,
  signal: AbortSignal,
) {
  const response = await api(`/collections/${encodeURIComponent(slug)}/chat`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(body),
    signal,
  });
  const reader = response.body!.pipeThrough(new TextDecoderStream()).getReader();
  let buffer = "";
  let finished = false;
  for (;;) {
    const { value, done } = await reader.read();
    if (done) break;
    buffer += value;
    // Un bloc SSE se termine par une ligne vide ; un morceau réseau peut en couper un en deux.
    const blocks = buffer.split("\n\n");
    buffer = blocks.pop()!;
    for (const block of blocks) {
      const name = /^event: (.*)$/m.exec(block)?.[1];
      const data = /^data: (.*)$/m.exec(block)?.[1];
      if (!name || data === undefined) continue;
      finished ||= name === "done" || name === "error";
      onEvent(name, JSON.parse(data));
    }
  }
  if (!finished) throw new ApiError("La réponse a été interrompue. Réessayez.");
}
