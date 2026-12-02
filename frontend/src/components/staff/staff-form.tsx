"use client";

import { Dialog } from "radix-ui";
import Pencil from "lucide-react/icons/pencil";
import { useEffect, useId, useRef, useState, type SubmitEvent } from "react";
import { IconButton } from "@/components/ui/icon-button";
import { attachStaff, listStaff, renameStaff } from "@/lib/api/client";
import { mutationMessage, type Dossier, type UpdateDossier } from "@/lib/notes";

type Staff = NonNullable<Dossier["staff"]>[number];
const inputClass = "mt-1 w-full rounded-lg border border-control-line bg-control px-3 py-2 text-sm";
const buttonClass = "rounded-lg border border-control-line px-3 py-2 text-sm disabled:opacity-50";
const dialogClass = "fixed top-1/2 left-1/2 z-50 max-h-[90dvh] w-[calc(100%-2rem)] max-w-md -translate-x-1/2 -translate-y-1/2 overflow-y-auto rounded-xl border border-control-line bg-panel p-4 shadow-xl";

export function StaffForm({ dossier, animeEntryId, member, onChange }: {
  dossier: Dossier; animeEntryId: number | null; member?: Staff; onChange: UpdateDossier;
}) {
  const [open, setOpen] = useState(false);
  const [busy, setBusy] = useState(false);
  return <Dialog.Root open={open} onOpenChange={(value) => { if (!busy) setOpen(value); }}>
    <Dialog.Trigger asChild>{member
      ? <IconButton icon={Pencil} label={`Modifier le nom de ${member.name}`} />
      : <button type="button" className="rounded-lg bg-action px-3 py-2 text-sm hover:bg-action-hover">Ajouter une personne</button>}
    </Dialog.Trigger>
    <Dialog.Portal>
      <Dialog.Overlay className="fixed inset-0 z-40 bg-black/70" />
      <Dialog.Content className={dialogClass}>
        <Dialog.Title className="text-lg font-semibold">{member ? "Modifier le nom" : "Ajouter une personne"}</Dialog.Title>
        <Dialog.Description className="mt-1 text-sm text-muted">{member
          ? "Le nom est partagé : cette modification sera visible dans tous les dossiers."
          : "Choisissez une personne locale ou créez-en une pour cette œuvre, sans rôle ni note obligatoire."}</Dialog.Description>
        <StaffFormFields dossier={dossier} animeEntryId={animeEntryId} member={member} busy={busy} setBusy={setBusy}
          onChange={onChange} onSuccess={() => setOpen(false)} />
      </Dialog.Content>
    </Dialog.Portal>
  </Dialog.Root>;
}

function StaffFormFields({ dossier, animeEntryId, member, busy, setBusy, onChange, onSuccess }: {
  dossier: Dossier; animeEntryId: number | null; member?: Staff; busy: boolean; setBusy: (busy: boolean) => void;
  onChange: UpdateDossier; onSuccess: () => void;
}) {
  const id = useId();
  const [name, setName] = useState(member?.name ?? "");
  const [people, setPeople] = useState<Staff[]>([]);
  const [load, setLoad] = useState<"loading" | "ready" | "error">("loading");
  const [attempt, setAttempt] = useState(0);
  const [error, setError] = useState("");
  const started = useRef(false);

  useEffect(() => {
    if (member) return;
    const controller = new AbortController();
    const timeout = setTimeout(() => controller.abort(), 10_000);
    let active = true;
    listStaff(controller.signal).then((result) => {
      if (active) { setPeople(result); setLoad("ready"); }
    }).catch(() => { if (active) setLoad("error"); }).finally(() => clearTimeout(timeout));
    return () => { active = false; clearTimeout(timeout); controller.abort(); };
  }, [member, attempt]);

  async function save(staffId?: number) {
    if (started.current) return;
    started.current = true; setBusy(true); setError("");
    try {
      if (member) {
        const updated = await renameStaff(member.id, name.trim());
        onChange((current) => ({ ...current, staff: (current.staff ?? []).map((person) => person.id === updated.id ? updated : person) }));
      } else {
        if (animeEntryId === null) throw new Error("Choisissez une œuvre pour ajouter une personne.");
        const updated = await attachStaff(dossier.franchise.id, animeEntryId, staffId === undefined ? { name: name.trim() } : { staff_id: staffId });
        onChange(() => updated);
      }
      onSuccess();
    } catch (caught) { setError(mutationMessage(caught)); }
    finally { started.current = false; setBusy(false); }
  }

  const trimmedName = name.trim();
  const visible = people.filter((person) => person.name.toLocaleLowerCase().includes(trimmedName.toLocaleLowerCase()));
  return <form onSubmit={(event: SubmitEvent<HTMLFormElement>) => {
    event.preventDefault();
    if (member && trimmedName) void save();
  }} className="mt-4 space-y-3">
    <div>
      <label htmlFor={`${id}-name`} className="text-sm font-medium">{member ? "Nom" : "Rechercher ou ajouter une personne"}</label>
      <input id={`${id}-name`} type={member ? "text" : "search"} required value={name} disabled={busy}
        onChange={(event) => setName(event.target.value)} className={inputClass} />
    </div>
    {!member && <section aria-label="Personnes existantes">
      {load === "loading" && <p role="status" className="mt-2 text-sm text-muted">Chargement des personnes…</p>}
      {load === "error" && <div className="mt-2"><p role="alert" className="text-sm text-danger">Impossible de lire les personnes locales.</p><button type="button" disabled={busy} className={buttonClass} onClick={() => { setLoad("loading"); setAttempt((value) => value + 1); }}>Réessayer</button></div>}
      {load === "ready" && <>
        {visible.length === 0 && <p className="mt-2 text-sm text-muted">Aucune personne trouvée.</p>}
        <ul className="mt-2 max-h-56 overflow-y-auto divide-y divide-line">{visible.map((person) => {
          const attached = (dossier.staff_memberships ?? []).some((item) => item.anime_entry_id === animeEntryId && item.staff_id === person.id);
          return <li key={person.id} className="flex items-center justify-between gap-2 py-2 text-sm">
            <span className="min-w-0 break-words">{person.name} <span className="text-xs text-muted">#{person.id}</span></span>
            <button type="button" disabled={busy || attached} onClick={() => void save(person.id)} aria-label={`Ajouter ${person.name} à cette œuvre`} className={`${buttonClass} shrink-0`}>{attached ? "Déjà présente" : "Ajouter"}</button>
          </li>;
        })}</ul>
      </>}
    </section>}
      {error && <p role="alert" className="text-sm text-danger">{error}</p>}
      <div className="flex flex-wrap justify-end gap-2">
        <Dialog.Close asChild><button type="button" disabled={busy} className={buttonClass}>Annuler</button></Dialog.Close>
        <button type={member ? "submit" : "button"} disabled={busy || !trimmedName || (!member && load !== "ready")}
          onClick={member ? undefined : () => void save()}
          className="max-w-full wrap-anywhere rounded-lg bg-action px-3 py-2 text-sm disabled:opacity-50">
          {busy ? "Enregistrement…" : member ? "Enregistrer" : trimmedName ? `Créer et ajouter « ${trimmedName} »` : "Créer et ajouter"}
        </button>
      </div>
  </form>;
}
