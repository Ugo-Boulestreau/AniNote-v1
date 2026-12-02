import type { Metadata } from "next";
import Link from "next/link";

import { AniListConnection } from "@/components/dossier/anilist-connection";

export const metadata: Metadata = { title: "Import AniList — AniNote" };

export default async function AniListImportPage({ searchParams }: PageProps<"/dossiers/import-anilist">) {
  const { connexion } = await searchParams;
  return <main className="mx-auto max-w-[90rem] space-y-4 px-4 py-6 sm:px-6 sm:py-8">
    <Link href="/dossiers" prefetch={false} className="text-sm font-medium text-accent underline underline-offset-4">
      Retour aux dossiers
    </Link>
    <h1 className="text-2xl font-semibold">Import AniList</h1>
    <AniListConnection result={typeof connexion === "string" ? connexion : undefined} />
  </main>;
}
