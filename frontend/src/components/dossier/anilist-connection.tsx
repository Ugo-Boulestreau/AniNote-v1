"use client";

import { useCallback, useEffect, useState } from "react";
import { AniListWatching } from "@/components/dossier/anilist-watching";
import type { components } from "@/lib/api/schema";

type AccountStatus = components["schemas"]["AniListAccountStatus"];

const accountPath = "/api/anilist/account";
const buttonClass = "inline-flex rounded-lg border border-control-line bg-control px-3 py-2 font-medium hover:bg-hover focus-visible:outline-2 focus-visible:outline-accent disabled:opacity-50";

const messages = new Map([
  ["annulee", "Connexion AniList annulée."],
  ["invalide", "La demande de connexion est expirée ou invalide. Relance la connexion."],
  ["echec", "Impossible de connecter le compte AniList. Vérifie la configuration puis réessaie."],
  ["indisponible", "La connexion AniList est indisponible."],
]);

export function AniListConnection({ result }: { result?: string }) {
  const [status, setStatus] = useState<AccountStatus | null>(null);
  const [error, setError] = useState("");
  const [signingOut, setSigningOut] = useState(false);
  const expireSession = useCallback(() => {
    setStatus((current) => current && { ...current, account: null });
    setError("Ta session AniList a expiré. Reconnecte ton compte.");
  }, []);

  useEffect(() => {
    const controller = new AbortController();
    fetch(`${accountPath}/session`, { signal: controller.signal, cache: "no-store" })
      .then(async (response) => {
        if (!response.ok) throw new Error();
        const value: AccountStatus = await response.json();
        if (!controller.signal.aborted) setStatus(value);
      })
      .catch(() => {
        if (!controller.signal.aborted) setError("Impossible de vérifier la connexion à AniList.");
      });
    return () => controller.abort();
  }, []);

  async function disconnect() {
    setSigningOut(true);
    setError("");
    try {
      const response = await fetch(`${accountPath}/logout`, { method: "POST" });
      if (!response.ok) throw new Error();
      setStatus((current) => current && { ...current, account: null });
    } catch {
      setError("La déconnexion a échoué. Réessaie.");
    } finally {
      setSigningOut(false);
    }
  }

  const message = error || (result && messages.get(result));
  return <>
    <section aria-label="Compte AniList" className="space-y-3 rounded-xl border border-line bg-panel p-4">
      {message && <p role="alert" className="text-danger">{message}</p>}
      {!status && !error && <p role="status" className="text-muted">Vérification de la connexion…</p>}
      {status && !status.login_url && <p className="text-muted">La connexion AniList n’est pas configurée sur ce PC.</p>}
      {status?.account
        ? <div className="flex flex-wrap items-center gap-3">
            <p>Connecté à AniList en tant que <strong>{status.account.name}</strong></p>
            <button type="button" onClick={disconnect} disabled={signingOut} className={buttonClass}>Déconnecter AniList</button>
          </div>
        : status?.login_url && <a href={status.login_url} className={buttonClass}>Connecter AniList</a>}
    </section>
    {status?.account && <AniListWatching key={status.account.id} onSessionExpired={expireSession} />}
  </>;
}
