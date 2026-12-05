import { Karla, Young_Serif } from "next/font/google";

// Police déclarée dans la mise en page de la vitrine : chaque marque ne précharge que les siennes.
const title = Young_Serif({ subsets: ["latin"], weight: "400", variable: "--font-title" });
const body = Karla({ subsets: ["latin"], variable: "--font-body" });

export default function BoulangerieLayout({ children }: { children: React.ReactNode }) {
  return <div className={`${title.variable} ${body.variable}`}>{children}</div>;
}
