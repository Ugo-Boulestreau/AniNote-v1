import Link from "next/link";
import { notFound } from "next/navigation";

import { DossierView } from "@/components/dossier/dossier-view";
import { readContextId } from "@/lib/dossier-navigation";

export default async function DossierPage({ params, searchParams }: PageProps<"/dossiers/[franchiseId]">) {
  const { franchiseId } = await params;
  const id = Number(franchiseId);
  if (!/^\d+$/.test(franchiseId) || !Number.isSafeInteger(id) || id < 1) notFound();
  const query = await searchParams;
  const animeId = readContextId(query.anime);
  const sourceId = readContextId(query.source);

  return (
    <main className="mx-auto max-w-[90rem] px-4 py-6 sm:px-6 sm:py-8">
      <Link href="/dossiers" prefetch={false} className="text-sm font-medium text-accent underline underline-offset-4">Retour aux dossiers</Link>
      <DossierView key={`${id}-${animeId}-${sourceId}`} franchiseId={id} initialAnimeId={animeId} initialSourceId={sourceId} />
    </main>
  );
}
