import Link from "next/link";

export default function HomePage() {
  return (
    <main className="mx-auto max-w-[90rem] px-4 py-6 sm:px-6 sm:py-8">
      <div className="max-w-2xl">
        <p className="mb-2 text-xs font-semibold tracking-widest text-accent uppercase">Anime · Notes · Sources</p>
        <h1 className="text-2xl leading-tight font-semibold tracking-tight sm:text-3xl">Votre blocnote anime.</h1>
        <p className="mt-3 leading-6 text-muted">Un espace personnel pour réunir vos franchises, vos notes et vos sources.</p>
        <Link href="/dossiers" prefetch={false}
          className="mt-5 inline-flex rounded-lg bg-action px-4 py-2 text-sm font-medium hover:bg-action-hover focus-visible:outline-2 focus-visible:outline-offset-4 focus-visible:outline-accent">
          Voir et créer mes dossiers
        </Link>
      </div>
    </main>
  );
}
