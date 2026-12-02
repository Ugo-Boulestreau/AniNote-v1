import Link from "next/link";
import { notFound } from "next/navigation";

import { FranchiseWorks } from "@/components/dossier/franchise-works";

export default async function NewDossierPage({ params, searchParams }: PageProps<"/dossiers/nouveau/[anilistId]">) {
  const { anilistId } = await params;
  const query = await searchParams;
  const id = Number(anilistId);
  if (!/^\d+$/.test(anilistId) || id < 1 || id > 2 ** 31 - 1) notFound();
  const rawCover = query.cover_image;
  const rootCoverImage = Array.isArray(rawCover) ? rawCover[0] ?? null : rawCover ?? null;

  return (
    <main className="mx-auto max-w-[90rem] px-4 py-6 sm:px-6 sm:py-8">
      <Link href="/" prefetch={false} className="text-sm font-medium text-accent underline underline-offset-4">Retour à la recherche</Link>
      <h1 className="mt-4 text-2xl font-semibold tracking-tight sm:text-3xl">Préparer un dossier de franchise</h1>
      <p className="mt-2 max-w-2xl text-muted">Explorez les relations de l’œuvre de départ, puis choisissez les œuvres à inclure dans votre dossier.</p>
      <FranchiseWorks key={id} anilistId={id} rootCoverImage={rootCoverImage} />
    </main>
  );
}
