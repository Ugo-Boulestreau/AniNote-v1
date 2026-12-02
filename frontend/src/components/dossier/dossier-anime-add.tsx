"use client";

import { Button, Theme } from "@radix-ui/themes";
import Plus from "lucide-react/icons/plus";
import { Dialog } from "radix-ui";
import { useRef, useState } from "react";

import { AnimeSearch } from "@/components/anime-search";
import { IconButton } from "@/components/ui/icon-button";
import { animeTitle } from "@/lib/anime";
import { addDossierAnime } from "@/lib/api/client";
import type { components } from "@/lib/api/schema";
import { mutationMessage, type Dossier, type UpdateDossier } from "@/lib/notes";

export function DossierAnimeAdd({ dossier, disabled, onChange, onSavingChange }: {
  dossier: Dossier; disabled: boolean; onChange: UpdateDossier;
  onSavingChange: (saving: boolean) => void;
}) {
  const [open, setOpen] = useState(false);
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState("");
  const started = useRef(false);
  const includedIds = new Set(dossier.anime_entries.map(({ anime_entry }) => anime_entry.anilist_id));

  async function add(anime: components["schemas"]["AnimeListItem"]) {
    if (started.current || disabled || includedIds.has(anime.anilist_id)) return;
    started.current = true;
    setSaving(true); onSavingChange(true); setError("");
    try {
      const saved = await addDossierAnime(dossier.franchise.id, {
        anilist_id: anime.anilist_id, title: animeTitle(anime.title), format: anime.format,
      });
      // Fusionner uniquement ce que cette opération modifie ; préserver les notes en cours.
      onChange((current) => ({ ...current,
        anime_entries: saved.anime_entries.map((included) => current.anime_entries.find(
          (existing) => existing.anime_entry.id === included.anime_entry.id) ?? included),
        franchise: { ...current.franchise, updated_at: saved.franchise.updated_at },
      }));
      setOpen(false);
    } catch (caught) { setError(mutationMessage(caught)); }
    finally { started.current = false; setSaving(false); onSavingChange(false); }
  }

  return <Dialog.Root open={open} onOpenChange={(value) => {
    if (!started.current) { setOpen(value); if (value) setError(""); }
  }}>
    <Dialog.Trigger asChild>
      <IconButton icon={Plus} label="Ajouter une œuvre au dossier" tone="accent" disabled={disabled}
        className="shrink-0 border border-control-line bg-control" />
    </Dialog.Trigger>
    <Dialog.Portal>
      <Dialog.Overlay className="fixed inset-0 z-40 bg-black/70" />
      <Theme asChild hasBackground={false} className="font-sans text-sm text-main">
        <Dialog.Content className="fixed top-1/2 left-1/2 z-50 max-h-[90dvh] w-[calc(100%-2rem)] max-w-3xl -translate-x-1/2 -translate-y-1/2 overflow-y-auto rounded-xl border border-control-line bg-control p-4 shadow-xl">
          <Dialog.Title className="text-lg font-semibold">Ajouter une œuvre</Dialog.Title>
          <Dialog.Description className="mt-1 mb-4 text-sm text-muted">
            Recherchez un anime à ajouter à « {dossier.franchise.name} ».
          </Dialog.Description>
          {error && <p role="alert" className="mb-3 text-sm text-danger">{error}</p>}
          <AnimeSearch disabled={saving || disabled} renderAction={(anime) => {
            const included = includedIds.has(anime.anilist_id);
            return <Button type="button" size="2" variant="soft" disabled={saving || disabled || included}
              aria-label={`${included ? "Déjà présent" : "Ajouter"} : ${animeTitle(anime.title)}`}
              onClick={() => void add(anime)}>{included ? "Déjà présent" : "Ajouter"}</Button>;
          }} />
          {saving && <p role="status" className="mt-3 text-sm text-muted">Ajout de l’œuvre…</p>}
          <div className="mt-4 flex justify-end">
            <Dialog.Close asChild><Button type="button" variant="soft" disabled={saving}>Fermer</Button></Dialog.Close>
          </div>
        </Dialog.Content>
      </Theme>
    </Dialog.Portal>
  </Dialog.Root>;
}
