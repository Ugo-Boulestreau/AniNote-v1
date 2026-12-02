import type { Metadata } from "next";
import type { ReactNode } from "react";
import { Theme } from "@radix-ui/themes";
import Link from "next/link";
import { AppNavigation } from "@/components/app-navigation";

import "./globals.css";

export const metadata: Metadata = {
  title: "AniNote — Blocnote anime",
  description: "Un blocnote personnel local pour vos franchises, notes et sources sur les anime.",
};

export default function RootLayout({ children }: { children: ReactNode }) {
  return (
    <html lang="fr">
      <body className="min-h-screen bg-canvas font-sans text-sm text-main antialiased">
        <Theme appearance="dark" accentColor="indigo" grayColor="gray" hasBackground={false} className="font-sans text-sm text-main">
          <header className="border-b border-line bg-panel/50">
            <div className="mx-auto grid max-w-[90rem] grid-cols-1 items-center gap-2 px-4 py-3 sm:grid-cols-[1fr_auto_1fr] sm:px-6">
              <Link href="/" prefetch={false} className="flex shrink-0 items-center gap-2 rounded font-semibold focus-visible:outline-2 focus-visible:outline-accent" aria-label="AniNote — Accueil">
                <span aria-hidden="true" className="flex size-8 items-center justify-center rounded-lg bg-action text-base text-main">A</span>
                <span className="text-lg tracking-tight">AniNote</span>
              </Link>
              <div className="justify-self-center"><AppNavigation /></div>
            </div>
          </header>
          {children}
          <footer className="mx-auto max-w-[90rem] border-t border-line px-4 py-4 text-xs leading-5 text-muted sm:px-6">Au collage d’un lien, seules ses métadonnées d’aperçu sont récupérées. Vos notes restent personnelles.</footer>
        </Theme>
      </body>
    </html>
  );
}
