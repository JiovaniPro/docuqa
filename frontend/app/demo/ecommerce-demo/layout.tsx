import { Archivo } from "next/font/google";

// Police déclarée dans la mise en page de la vitrine : chaque marque ne précharge que les siennes.
const archivo = Archivo({ subsets: ["latin"], axes: ["wdth"], variable: "--font-archivo" });

export default function CordeluneLayout({ children }: { children: React.ReactNode }) {
  return <div className={archivo.variable}>{children}</div>;
}
