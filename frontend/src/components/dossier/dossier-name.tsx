"use client";

import { TextField } from "@radix-ui/themes";
import Pencil from "lucide-react/icons/pencil";
import { useId, useRef, useState, type SubmitEvent } from "react";
import { IconButton } from "@/components/ui/icon-button";
import { renameDossier } from "@/lib/api/client";
import { mutationMessage, type Dossier, type UpdateDossier } from "@/lib/notes";

export function DossierName({ franchise, disabled, onChange, onSavingChange }: {
  franchise: Dossier["franchise"];
  disabled: boolean;
  onChange: UpdateDossier;
  onSavingChange: (saving: boolean) => void;
}) {
  const inputId = useId();
  const [editing, setEditing] = useState(false);
  const [name, setName] = useState(franchise.name);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const started = useRef(false);

  async function save(event: SubmitEvent<HTMLFormElement>) {
    event.preventDefault();
    if (started.current || !name.trim()) return;
    started.current = true;
    setBusy(true);
    onSavingChange(true);
    setError("");
    try {
      const saved = await renameDossier(franchise.id, name.trim());
      onChange((current) => ({ ...current, franchise: saved.franchise }));
      setEditing(false);
    } catch (caught) { setError(mutationMessage(caught)); }
    finally { started.current = false; setBusy(false); onSavingChange(false); }
  }

  return <div className="mt-2">
    <div className={editing ? "sr-only" : "flex items-start gap-2"}>
      <h1 id="dossier-title" className="min-w-0 break-words text-2xl font-semibold tracking-tight sm:text-3xl">{franchise.name}</h1>
      {!editing && <IconButton icon={Pencil} label="Modifier le nom du dossier" disabled={disabled} className="shrink-0"
        onClick={() => { setName(franchise.name); setError(""); setEditing(true); }} />}
    </div>
    {editing && <form onSubmit={(event) => void save(event)} className="space-y-2">
      <label htmlFor={inputId} className="text-sm text-muted">Nom du dossier</label>
      <TextField.Root id={inputId} value={name} onChange={(event) => setName(event.target.value)}
        autoFocus required disabled={busy} className="w-full" />
      {error && <p role="alert" className="text-sm text-danger">{error}</p>}
      <div className="flex flex-wrap gap-2">
        <button type="submit" disabled={busy || disabled || !name.trim()}
          className="rounded-lg bg-action px-3 py-2 text-sm text-main hover:bg-action-hover disabled:opacity-50">{busy ? "Enregistrement…" : "Enregistrer"}</button>
        <button type="button" disabled={busy} onClick={() => setEditing(false)}
          className="rounded-lg border border-control-line px-3 py-2 text-sm disabled:opacity-50">Annuler</button>
      </div>
    </form>}
  </div>;
}
