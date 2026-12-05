import { getImageProps, type ImageLoaderProps } from "next/image";
import type { Photo as Shot } from "@/lib/credits";

/** Photo servie et redimensionnée par le CDN d'Unsplash, rendue par le serveur (aucun JavaScript par image).
 * Dimensions fixées : aucun décalage à l'affichage. Si elle ne charge pas, le dégradé de la marque (.photo)
 * reste à sa place et la description est conservée (voir PhotoFallback). */
export function Photo({
  shot,
  width,
  height,
  sizes,
  hero = false,
  className = "",
}: {
  shot: Shot;
  width: number;
  height: number;
  sizes: string;
  hero?: boolean;
  className?: string;
}) {
  const loader = ({ src, width: w }: ImageLoaderProps) =>
    // La photo du hero est sous un voile sombre : elle supporte une compression plus forte.
    `https://images.unsplash.com/${src}?w=${w}&h=${Math.round((w * height) / width)}&fit=crop&auto=format&q=${hero ? 40 : 52}`;
  const { props } = getImageProps({
    loader,
    src: shot.id,
    alt: shot.alt,
    width,
    height,
    sizes,
    loading: hero ? "eager" : "lazy",
    fetchPriority: hero ? "high" : undefined,
  });
  return (
    <div className={`photo ${className}`}>
      {/* eslint-disable-next-line @next/next/no-img-element, jsx-a11y/alt-text -- attributs produits par next/image */}
      <img {...props} className="size-full object-cover" />
    </div>
  );
}
