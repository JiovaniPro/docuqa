import type { Source } from "@/lib/api";

// [1] (ou 【1】, écrit par certains modèles), **gras**, *italique*.
const TOKEN = /((?:\[\d+\]|【\d+】)[.,;]?|\*\*[^*\n]+\*\*|\*[^*\s][^*\n]*\*)/g;

/** Affiche la réponse en texte (jamais en HTML injecté) et rend chaque citation cliquable. */
export function Answer({
  text,
  sources,
  onCite,
}: {
  text: string;
  sources: Source[];
  onCite: (source: Source) => void;
}) {
  // ponytail: seuls les puces, le gras et l'italique ; une bibliothèque Markdown si le besoin grandit.
  // Espace insécable avant une citation : la pastille ne part pas seule à la ligne.
  const parts = text
    .replace(/^(\s*)[*-] +/gm, "$1• ")
    .replace(/ +(?=[[【]\d)/g, "\u00a0")
    .split(TOKEN);
  return (
    <div className="leading-7 break-words whitespace-pre-wrap text-slate-800">
      {parts.map((part, i) => {
        if (i % 2 === 0) return part;
        if (part.startsWith("**")) return <strong key={i}>{part.slice(2, -2)}</strong>;
        if (part.startsWith("*")) return <em key={i}>{part.slice(1, -1)}</em>;
        const [, number, punctuation] = /(\d+)\D([.,;]?)$/.exec(part)!;
        const source = sources.find((s) => s.n === Number(number));
        if (!source) return part;
        return (
          // La ponctuation reste collée à la pastille (24 px, zone cliquable élargie).
          <span key={i} className="whitespace-nowrap">
            <button
              type="button"
              onClick={() => onCite(source)}
              aria-label={`Source ${source.n} : ${source.document}, page ${source.page}`}
              className="relative mx-0.5 inline-flex size-6 cursor-pointer items-center justify-center rounded-lg bg-brand-100 align-text-bottom text-xs font-bold text-brand-900 transition-colors after:absolute after:-inset-1.5 hover:bg-ink hover:text-white"
            >
              {source.n}
            </button>
            {punctuation}
          </span>
        );
      })}
    </div>
  );
}
