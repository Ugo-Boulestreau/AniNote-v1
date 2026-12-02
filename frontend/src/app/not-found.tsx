import Link from "next/link";

export default function NotFound() {
  return (
    <main className="mx-auto max-w-[90rem] px-4 py-6 sm:px-6 sm:py-8">
      <h1 className="text-2xl font-semibold tracking-tight">Page introuvable</h1>
      <Link href="/" className="mt-4 inline-block text-accent underline underline-offset-4">Retour à l’accueil</Link>
    </main>
  );
}
