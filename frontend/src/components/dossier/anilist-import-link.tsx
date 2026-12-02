import Link from "next/link";

export function AniListImportLink() {
  return <div className="flex justify-end">
    <Link href="/dossiers/import-anilist" prefetch={false}
      className="rounded-lg border border-control-line bg-control px-3 py-2 font-medium text-accent hover:bg-hover focus-visible:outline-2 focus-visible:outline-accent">
      Import AniList
    </Link>
  </div>;
}
