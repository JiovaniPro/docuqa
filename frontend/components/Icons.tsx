import Image from "next/image";
import logoInverse from "@/assets/logo-inverse.png";
import mark from "@/assets/mark.png";

// Icônes SVG au trait (une seule épaisseur) : pas d'emoji, pas de bibliothèque.
const PATHS = {
  chat: "M21 12a8 8 0 0 1-11.6 7.1L4 20l1-4.6A8 8 0 1 1 21 12Z",
  file: "M7 3h7l5 5v11a2 2 0 0 1-2 2H7a2 2 0 0 1-2-2V5a2 2 0 0 1 2-2ZM14 3v5h5",
  upload: "M12 16V4m0 0L7 9m5-5 5 5M4 17v2a2 2 0 0 0 2 2h12a2 2 0 0 0 2-2v-2",
  send: "M12 19V5m0 0-6 6m6-6 6 6",
  plus: "M12 5v14M5 12h14",
  arrow: "M5 12h14m0 0-6-6m6 6-6 6",
  back: "M19 12H5m0 0 6 6m-6-6 6-6",
  logout: "M15 17l5-5-5-5M20 12H9M11 4H6a2 2 0 0 0-2 2v12a2 2 0 0 0 2 2h5",
  trash: "M4 7h16M10 11v6M14 11v6M6 7l1 13h10l1-13M9 7V4h6v3",
  close: "M6 6l12 12M18 6 6 18",
  check: "M5 12.5l4.5 4.5L19 7",
  copy: "M9 9h10v11H9zM5 15V4h10",
  shield: "M12 3l8 3v6c0 4.500-3.400 7.700-8 9-4.600-1.300-8-4.500-8-9V6l8-3Zm-3.500 9 2.500 2.500 4.500-5",
  quote: "M5 5h14v11H9l-4 4V5Zm4 5h6M9 13h4",
  alert: "M12 8v5m0 3.500v.01M10.300 4.200 2.800 17.500A2 2 0 0 0 4.500 20.500h15a2 2 0 0 0 1.700-3L13.700 4.200a2 2 0 0 0-3.400 0Z",
  store: "M4 10v10h16V10M3 10l2-6h14l2 6a3 3 0 0 1-6 0 3 3 0 0 1-6 0 3 3 0 0 1-6 0ZM10 20v-5h4v5",
  users: "M9 11a3.5 3.5 0 1 0 0-7 3.5 3.5 0 0 0 0 7ZM2.5 20a6.5 6.5 0 0 1 13 0M16 4.5a3.5 3.5 0 0 1 0 6.500M18 14.500a6.500 6.500 0 0 1 3.500 5.500",
  inbox: "M4 13l3-8h10l3 8v6H4v-6Zm0 0h5a3 3 0 0 0 6 0h5",
  settings: "M4 7h9M19 7h1M4 17h1M11 17h9M16 9.500a2.500 2.500 0 1 0 0-5 2.500 2.500 0 0 0 0 5ZM8 19.500a2.500 2.500 0 1 0 0-5 2.500 2.500 0 0 0 0 5Z",
} as const;

export type IconName = keyof typeof PATHS;

export function Icon({ name, className = "size-5" }: { name: IconName; className?: string }) {
  return (
    <svg
      viewBox="0 0 24 24"
      fill="none"
      stroke="currentColor"
      strokeWidth="1.75"
      strokeLinecap="round"
      strokeLinejoin="round"
      aria-hidden="true"
      className={`shrink-0 ${className}`}
    >
      <path d={PATHS[name]} />
    </svg>
  );
}

/** Logo complet, version à texte blanc pour les fonds marine. */
export function Brand() {
  return <Image src={logoInverse} alt="DocuQA" unoptimized priority className="h-9 w-auto" />;
}

/** Symbole seul, aux couleurs d'origine : à poser sur fond clair. */
export function Mark({ className }: { className: string }) {
  return <Image src={mark} alt="" unoptimized className={`h-auto ${className}`} />;
}
