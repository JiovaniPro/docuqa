import type { Metadata, Viewport } from "next";
import { Plus_Jakarta_Sans } from "next/font/google";
import "./globals.css";

// next/font télécharge la police au build et la sert nous-mêmes : aucun appel à Google côté visiteur.
const jakarta = Plus_Jakarta_Sans({ subsets: ["latin"], variable: "--font-jakarta" });

export const metadata: Metadata = {
  title: "DocuQA — assistant documentaire",
  description: "Posez vos questions : réponses tirées de vos documents, avec sources.",
};

export const viewport: Viewport = { themeColor: "#092c50" };

export default function RootLayout({ children }: { children: React.ReactNode }) {
  return (
    <html lang="fr" className={jakarta.variable}>
      <body>{children}</body>
    </html>
  );
}
