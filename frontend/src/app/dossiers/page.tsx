import type { Metadata } from "next";
import { AnimeSearch } from "@/components/anime-search";
import { AniListImportLink } from "@/components/dossier/anilist-import-link";
import { DossierList } from "@/components/dossier/dossier-list";

export const metadata: Metadata = { title: "Dossiers — AniNote" };

export default function DossiersPage() {
  return <main className="mx-auto max-w-[90rem] space-y-6 px-4 py-6 sm:px-6 sm:py-8">
    <AniListImportLink />
    <AnimeSearch />
    <DossierList />
  </main>;
}
