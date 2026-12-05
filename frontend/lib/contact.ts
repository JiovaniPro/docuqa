// Page contact : publique, sans code d'accès. Le jeton de conversation reste dans ce navigateur.
import { useMemo, useSyncExternalStore } from "react";
import type { Citation } from "@/lib/agent";
import { ApiError } from "@/lib/api";

export type Talk = { id: number; token: string };
export type Conversation = {
  statut: "en_cours" | "en_attente" | "repondu";
  /** Vrai dans les démos : le visiteur peut voir le travail de l'agent. */
  coulisses?: boolean;
  messages: { auteur: "prospect" | "entreprise"; texte: string; citations: Citation[] }[];
};

export async function contactApi<T>(path: string, token = "", body?: object): Promise<T> {
  const headers: Record<string, string> = {};
  if (token) headers["X-Conversation-Token"] = token;
  if (body) headers["Content-Type"] = "application/json";
  let response: Response;
  try {
    response = await fetch(`/api/contact/${path}`, {
      method: body ? "POST" : "GET",
      headers,
      body: body && JSON.stringify(body),
    });
  } catch {
    throw new ApiError("Serveur injoignable. Vérifiez votre connexion puis réessayez.");
  }
  if (response.ok) return response.json();
  const detail = await response.json().then(
    (b) => b.detail,
    () => null,
  );
  throw new ApiError(typeof detail === "string" ? detail : "Le service est momentanément indisponible. Réessayez dans un instant.", response.status);
}

const key = (slug: string) => `docuqa-contact-${slug}`;
const listeners = new Set<() => void>();
const memory = new Map<string, string>(); // si le navigateur bloque le stockage

function raw(slug: string): string {
  try {
    return localStorage.getItem(key(slug)) ?? memory.get(slug) ?? "";
  } catch {
    return memory.get(slug) ?? "";
  }
}

export function saveTalk(slug: string, talk: Talk | null) {
  const text = talk ? JSON.stringify(talk) : "";
  memory.set(slug, text);
  try {
    if (talk) localStorage.setItem(key(slug), text);
    else localStorage.removeItem(key(slug));
  } catch {}
  listeners.forEach((notify) => notify());
}

export function useTalk(slug: string): Talk | null {
  const text = useSyncExternalStore(
    (notify) => {
      listeners.add(notify);
      return () => void listeners.delete(notify);
    },
    () => raw(slug),
    () => "",
  );
  return useMemo(() => {
    try {
      const talk = JSON.parse(text);
      return typeof talk?.id === "number" && typeof talk?.token === "string" ? talk : null;
    } catch {
      return null;
    }
  }, [text]);
}
