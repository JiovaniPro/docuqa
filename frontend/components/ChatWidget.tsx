"use client";

import { useEffect, useRef, useState } from "react";
import { ContactChat } from "@/components/ContactChat";
import { Icon } from "@/components/Icons";
import type { Theme } from "@/lib/vitrine";

/** Bulle de discussion. Élément <dialog> natif : à côté de la page sur ordinateur, modal et plein écran sur mobile. */
export function ChatWidget({ slug, company, theme }: { slug: string; company: string; theme: Theme }) {
  const [open, setOpen] = useState(false);
  const [used, setUsed] = useState(false); // aucun appel à l'API tant que le widget n'a pas été ouvert
  const dialog = useRef<HTMLDialogElement>(null);
  const bubble = useRef<HTMLButtonElement>(null);
  const wasOpen = useRef(false);

  useEffect(() => {
    const box = dialog.current!;
    if (open) {
      if (window.matchMedia("(max-width: 639px)").matches) box.showModal();
      else box.show();
      box.querySelector("textarea")?.focus();
    } else if (box.open || wasOpen.current) {
      box.close();
      bubble.current?.focus();
    }
    wasOpen.current = open;
  }, [open]);

  // Fermeture décidée par le navigateur (bouton « retour » sur Android) : l'état suit.
  useEffect(() => {
    const box = dialog.current!;
    const closed = () => setOpen(false);
    box.addEventListener("close", closed);
    return () => box.removeEventListener("close", closed);
  }, []);

  const toggle = () => {
    setUsed(true);
    setOpen((value) => !value);
  };

  return (
    <>
      <button
        ref={bubble}
        type="button"
        onClick={toggle}
        aria-expanded={open}
        aria-label={open ? "Fermer la discussion" : "Ouvrir la discussion"}
        className="fixed right-4 bottom-4 z-30 grid size-14 cursor-pointer place-items-center rounded-full text-white shadow-lift ring-2 ring-white sm:right-5 sm:bottom-5"
        style={{ background: theme.accent }}
      >
        <Icon name={open ? "close" : "chat"} className="size-6" />
      </button>
      <dialog
        ref={dialog}
        aria-label={`Discussion avec ${company}`}
        onKeyDown={(e) => {
          // Une source ouverte par-dessus se ferme seule : Échap ne ferme le widget que depuis lui-même.
          if (e.key !== "Escape" || (e.target as Element).closest("dialog") !== dialog.current) return;
          e.preventDefault();
          setOpen(false);
        }}
        className="fixed z-40 m-0 flex-col overflow-hidden p-0 text-slate-800 shadow-2xl backdrop:bg-ink/60 open:flex max-sm:inset-0 max-sm:h-dvh max-sm:max-h-none max-sm:w-full max-sm:max-w-none sm:inset-auto sm:right-5 sm:bottom-24 sm:h-[min(36rem,calc(100dvh-7.5rem))] sm:max-h-none sm:w-96 sm:rounded-2xl sm:border sm:border-slate-300"
        style={{ background: theme.page }}
      >
        <div className="on-dark flex items-center gap-3 px-4 py-3 text-white" style={{ background: theme.head }}>
          <div className="min-w-0 flex-1">
            <p className="font-bold break-words">{company}</p>
            <p className="text-xs text-white/85">Assistant en ligne</p>
          </div>
          <button type="button" aria-label="Fermer la discussion" className="btn size-11 px-0 text-white hover:bg-white/15" onClick={() => setOpen(false)}>
            <Icon name="close" />
          </button>
        </div>
        {used && <ContactChat slug={slug} company={company} accent={theme.accent} compact active={open} />}
      </dialog>
    </>
  );
}
