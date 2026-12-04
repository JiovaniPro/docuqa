"use client";

import { useEffect, useRef } from "react";
import { Icon } from "@/components/Icons";
import type { Source } from "@/lib/api";

/** Pour la lecture : recolle les lignes coupées par l'extraction PDF et retire les marques Markdown. */
export function readable(text: string) {
  return text
    .replace(/([^.:!?\n])\n(?=[a-zà-ÿ0-9])/g, "$1 ")
    .replace(/^#{1,6} +/gm, "")
    .replace(/\*\*?([^*\n]+)\*\*?/g, "$1");
}

/** Panneau latéral. <dialog> natif : piège le focus, se ferme avec Échap, rend le focus ensuite. */
export function SourcePanel({ source, onClose }: { source: Source; onClose: () => void }) {
  const ref = useRef<HTMLDialogElement>(null);
  useEffect(() => {
    if (!ref.current?.open) ref.current?.showModal();
  }, []);

  return (
    <dialog
      ref={ref}
      onClose={onClose}
      onClick={(e) => e.target === ref.current && ref.current?.close()}
      aria-labelledby="source-title"
      className="mt-0 mr-0 mb-0 ml-auto h-dvh max-h-none w-full max-w-lg animate-slide bg-slate-50 p-0 text-slate-800 shadow-2xl backdrop:bg-ink/60 backdrop:backdrop-blur-sm sm:rounded-l-3xl"
    >
      <div className="flex h-full flex-col">
        <div className="flex items-start gap-3 border-b border-slate-200 bg-white p-5">
          <span className="grid size-11 shrink-0 place-items-center rounded-xl bg-brand-50 text-brand-700">
            <Icon name="file" />
          </span>
          <div className="min-w-0 flex-1">
            <h2 id="source-title" className="font-bold break-words">
              {source.document}
            </h2>
            <p className="text-sm text-slate-600">
              Page {source.page} · Source {source.n}
            </p>
          </div>
          <button type="button" aria-label="Fermer" className="btn-secondary size-11 px-0" onClick={() => ref.current?.close()}>
            <Icon name="close" />
          </button>
        </div>
        <div tabIndex={0} className="flex-1 overflow-y-auto p-5">
          <p className="mb-3 text-xs font-semibold tracking-wider text-slate-600 uppercase">Passage utilisé</p>
          <blockquote className="card p-5 text-[0.95rem] leading-7 break-words whitespace-pre-wrap">
            {readable(source.content)}
          </blockquote>
        </div>
      </div>
    </dialog>
  );
}
