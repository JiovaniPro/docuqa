"use client";

import { useEffect } from "react";

/** Une seule écoute pour toute la page : une photo qui échoue s'efface et laisse voir le fond de marque. */
export function PhotoFallback() {
  useEffect(() => {
    const hide = (image: EventTarget | null) => {
      if (image instanceof HTMLImageElement && image.closest(".photo")) image.dataset.failed = "";
    };
    const failed = (event: Event) => hide(event.target);
    document.addEventListener("error", failed, true);
    // Échecs survenus avant que le script ne soit prêt.
    document.querySelectorAll<HTMLImageElement>(".photo img").forEach((i) => i.complete && i.currentSrc && !i.naturalWidth && hide(i));
    return () => document.removeEventListener("error", failed, true);
  }, []);
  return null;
}
