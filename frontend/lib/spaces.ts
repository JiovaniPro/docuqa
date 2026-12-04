// Espaces personnels connus de ce navigateur. Le jeton reste en localStorage : il survit à la
// fermeture de l'onglet, et le serveur n'en garde que l'empreinte.
import { useMemo, useSyncExternalStore } from "react";

export type Space = { id: string; token: string; accepted: boolean };

const KEY = "docuqa-spaces";
const listeners = new Set<() => void>();

function raw(): string {
  try {
    return localStorage.getItem(KEY) ?? "[]";
  } catch {
    return "[]"; // stockage bloqué par le navigateur
  }
}

function parse(text: string): Space[] {
  try {
    const list: unknown = JSON.parse(text);
    return Array.isArray(list) ? list.filter((s) => typeof s?.id === "string" && typeof s?.token === "string") : [];
  } catch {
    return [];
  }
}

function write(list: Space[]) {
  try {
    localStorage.setItem(KEY, JSON.stringify(list));
  } catch {}
  listeners.forEach((notify) => notify());
}

/** N'écrase jamais un jeton déjà connu : un lien erroné ne doit pas faire perdre l'accès. */
export function addSpace(space: Space) {
  const list = parse(raw());
  if (!list.some((s) => s.id === space.id && s.token === space.token)) write([...list, space]);
}

export const removeSpace = (id: string) => write(parse(raw()).filter((s) => s.id !== id));

export const acceptWarning = (id: string) =>
  write(parse(raw()).map((s) => (s.id === id ? { ...s, accepted: true } : s)));

export const spaceTokens = () =>
  parse(raw())
    .map((s) => s.token)
    .filter((t) => /^[\w-]+$/.test(t))
    .slice(-50)
    .join(",");

export function useSpaces(): Space[] {
  const text = useSyncExternalStore(
    (notify) => {
      listeners.add(notify);
      return () => void listeners.delete(notify);
    },
    raw,
    () => "[]",
  );
  return useMemo(() => parse(text), [text]);
}

export const formatDate = (iso: string) =>
  new Date(iso).toLocaleString("fr-FR", { day: "numeric", month: "long", hour: "2-digit", minute: "2-digit" });
