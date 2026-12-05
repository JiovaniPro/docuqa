// Bouton rendu par le serveur : le widget écoute les clics sur [data-ask] et écrit la question, sans l'envoyer.
export function AskButton({ question, label, className }: { question: string; label?: string; className: string }) {
  return (
    <button type="button" aria-haspopup="dialog" className={className} data-ask={question}>
      {label ?? question}
    </button>
  );
}
