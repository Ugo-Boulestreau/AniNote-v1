"use client";

import { AlertDialog, Dialog, Select } from "radix-ui";
import { Table } from "@radix-ui/themes";
import Pencil from "lucide-react/icons/pencil";
import Trash from "lucide-react/icons/trash";
import { useId, useRef, useState, type ReactNode, type SubmitEvent } from "react";
import { IconButton } from "@/components/ui/icon-button";
import { attachStaff, createCredit, deleteCredit, updateCredit } from "@/lib/api/client";
import { creditLabel, creditScopeLabel, parseEpisodes, roleSuggestions, scopeLabels, type Credit, type CreditScope } from "@/lib/credits";
import { mutationMessage, type Dossier, type UpdateDossier } from "@/lib/notes";

type Context = { dossier: Dossier; animeEntryId: number; staffId: number; onChange: UpdateDossier };
const inputClass = "mt-1 w-full rounded-lg border border-control-line bg-control px-3 py-2 text-sm";
const buttonClass = "rounded-lg border border-control-line px-3 py-2 text-sm disabled:opacity-50";
const dialogClass = "fixed top-1/2 left-1/2 z-50 max-h-[90dvh] w-[calc(100%-2rem)] max-w-md -translate-x-1/2 -translate-y-1/2 overflow-y-auto rounded-xl border border-control-line bg-panel p-4 shadow-xl";

export function CreditList({ credits, actions }: { credits: Credit[]; actions?: (credit: Credit) => ReactNode }) {
  if (credits.length === 0) return null;
  return <Table.Root size="1" variant="ghost" layout="fixed" className="mt-3">
    <caption className="sr-only">Crédits : rôles et portées</caption>
    <Table.Header><Table.Row>
      <Table.ColumnHeaderCell width={actions ? "calc((100% - 5rem) / 2)" : "50%"} className="text-xs font-medium text-muted">Rôle</Table.ColumnHeaderCell>
      <Table.ColumnHeaderCell className="text-xs font-medium text-muted">Portée</Table.ColumnHeaderCell>
      {actions && <Table.ColumnHeaderCell width="5rem" justify="end" className="text-xs font-medium text-muted">Actions</Table.ColumnHeaderCell>}
    </Table.Row></Table.Header>
    <Table.Body>{credits.map((credit) => <Table.Row key={credit.id} align="center">
      <Table.RowHeaderCell py="3" className="break-words text-main">{credit.role ?? "Rôle à renseigner"}</Table.RowHeaderCell>
      <Table.Cell py="3" className="break-words text-main">{creditScopeLabel(credit)}</Table.Cell>
      {actions && <Table.Cell py="3" justify="end"><div className="flex justify-end">{actions(credit)}</div></Table.Cell>}
    </Table.Row>)}</Table.Body>
  </Table.Root>;
}

export function StaffCredits(props: Context) {
  const { dossier, animeEntryId, staffId, onChange } = props;
  const credits = (dossier.credits ?? []).filter((credit) => credit.anime_entry_id === animeEntryId && credit.staff_id === staffId);
  const attached = (dossier.staff_memberships ?? []).some((item) => item.anime_entry_id === animeEntryId && item.staff_id === staffId);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const started = useRef(false);
  async function attach() {
    if (started.current) return;
    started.current = true; setBusy(true); setError("");
    try { const updated = await attachStaff(dossier.franchise.id, animeEntryId, { staff_id: staffId }); onChange(() => updated); }
    catch (caught) { setError(mutationMessage(caught)); }
    finally { started.current = false; setBusy(false); }
  }
  return <section aria-label="Crédits" className="mt-3">
    <div className="flex flex-wrap items-center justify-between gap-2"><p className="text-base font-semibold">Crédits</p>{attached && <CreditForm {...props} />}</div>
    {!attached && <div className="mt-2"><p className="text-xs text-muted">Cette personne est mentionnée dans la documentation. Rattachez-la à l’œuvre pour renseigner ses crédits.</p><button type="button" disabled={busy} onClick={() => void attach()} className={`${buttonClass} mt-2`}>{busy ? "Rattachement…" : "Rattacher à l’œuvre"}</button></div>}
    {error && <p role="alert" className="mt-2 text-sm text-danger">{error}</p>}
    {credits.length === 0 && attached && <p className="mt-2 text-xs text-muted">Aucun crédit renseigné.</p>}
    <CreditList credits={credits} actions={(credit) => <><CreditForm {...props} credit={credit} /><CreditRemove {...props} credit={credit} /></>} />
  </section>;
}

function CreditForm(props: Context & { credit?: Credit }) {
  const [open, setOpen] = useState(false);
  const [busy, setBusy] = useState(false);
  return <Dialog.Root open={open} onOpenChange={(value) => { if (!busy) setOpen(value); }}>
    <Dialog.Trigger asChild>{props.credit
      ? <IconButton icon={Pencil} label={`Modifier le crédit ${creditLabel(props.credit)}`} />
      : <button type="button" className={`${buttonClass} text-accent`}>Ajouter un crédit</button>}</Dialog.Trigger>
    <Dialog.Portal><Dialog.Overlay className="fixed inset-0 z-40 bg-black/70" /><Dialog.Content className={dialogClass}>
      <Dialog.Title className="text-lg font-semibold">{props.credit ? "Modifier le crédit" : "Ajouter un crédit"}</Dialog.Title>
      <Dialog.Description className="mt-1 break-words text-sm text-muted">{(props.dossier.staff ?? []).find((member) => member.id === props.staffId)?.name} · {props.dossier.anime_entries.find((item) => item.anime_entry.id === props.animeEntryId)?.anime_entry.title}. Ce crédit est partagé par tous les dossiers qui l’utilisent ; les notes personnelles restent propres au dossier.</Dialog.Description>
      <CreditFields {...props} busy={busy} setBusy={setBusy} onSuccess={() => setOpen(false)} />
    </Dialog.Content></Dialog.Portal>
  </Dialog.Root>;
}

function CreditFields({ dossier, animeEntryId, staffId, onChange, credit, busy, setBusy, onSuccess }: Context & {
  credit?: Credit; busy: boolean; setBusy: (busy: boolean) => void; onSuccess: () => void;
}) {
  const id = useId();
  const [role, setRole] = useState(credit?.role ?? "");
  const [scope, setScope] = useState<CreditScope>(credit?.scope ?? "anime");
  const [episodes, setEpisodes] = useState((credit?.episode_numbers ?? []).join(", "));
  const [sequence, setSequence] = useState(credit?.sequence_label ?? "");
  const [error, setError] = useState("");
  const started = useRef(false);
  async function submit(event: SubmitEvent<HTMLFormElement>) {
    event.preventDefault();
    if (started.current) return;
    setError("");
    try {
      const body = {
        provider: credit?.provider ?? null, external_reference: credit?.external_reference ?? null,
        role: role.trim() || null, scope,
        episode_numbers: scope === "episodes" ? parseEpisodes(episodes) : [],
        sequence_label: scope === "sequence" ? sequence.trim() : null,
      };
      if (scope === "sequence" && !body.sequence_label) throw new Error("Renseignez le nom de la séquence.");
      started.current = true; setBusy(true);
      if (credit) {
        const saved = await updateCredit(dossier.franchise.id, animeEntryId, staffId, credit.id, body);
        onChange((current) => ({
          ...current,
          credits: current.credits?.map((item) => item.id === saved.id ? saved : item),
        }));
      } else {
        const updated = await createCredit(dossier.franchise.id, animeEntryId, staffId, body);
        onChange(() => updated);
      }
      onSuccess();
    } catch (caught) { setError(mutationMessage(caught)); }
    finally { started.current = false; setBusy(false); }
  }
  return <form onSubmit={submit} className="mt-4 space-y-3">
    <div><label htmlFor={`${id}-role`} className="text-sm">Rôle (facultatif)</label>
      <input id={`${id}-role`} value={role} disabled={busy} onChange={(event) => setRole(event.target.value)} list={`${id}-roles`} className={inputClass} />
      <datalist id={`${id}-roles`}>{roleSuggestions.map((value) => <option key={value} value={value} />)}</datalist>
      <p className="mt-1 text-xs text-muted">Choisissez une suggestion ou saisissez votre propre rôle.</p></div>
    <div><label id={`${id}-scope-label`} htmlFor={`${id}-scope`} className="text-sm">Portée</label>
      <Select.Root value={scope} onValueChange={(value: CreditScope) => { setScope(value); setError(""); }} disabled={busy}>
        <Select.Trigger id={`${id}-scope`} aria-labelledby={`${id}-scope-label`} className={`${inputClass} flex items-center justify-between`}><Select.Value /><Select.Icon>⌄</Select.Icon></Select.Trigger>
        <Select.Portal><Select.Content position="popper" className="z-50 rounded-lg border border-control-line bg-control p-1 shadow-xl"><Select.Viewport>
          {Object.entries(scopeLabels).map(([value, label]) => <Select.Item key={value} value={value} className="rounded px-3 py-2 text-sm outline-none data-highlighted:bg-hover"><Select.ItemText>{label}</Select.ItemText></Select.Item>)}
        </Select.Viewport></Select.Content></Select.Portal>
      </Select.Root></div>
    {scope === "episodes" && <div><label htmlFor={`${id}-episodes`} className="text-sm">Numéros des épisodes</label><input id={`${id}-episodes`} required value={episodes} disabled={busy} onChange={(event) => setEpisodes(event.target.value)} aria-describedby={`${id}-episodes-help`} className={inputClass} placeholder="1, 2, 3" />
      <p id={`${id}-episodes-help`} className="mt-1 text-xs text-muted">Espaces, virgules ou points-virgules. Les doublons sont retirés et les épisodes triés. L’épisode 0 est accepté.</p></div>}
    {scope === "sequence" && <div><label htmlFor={`${id}-sequence`} className="text-sm">Nom de la séquence</label><input id={`${id}-sequence`} required value={sequence} disabled={busy} onChange={(event) => setSequence(event.target.value)} list={`${id}-sequences`} className={inputClass} /><datalist id={`${id}-sequences`}><option value="Opening" /><option value="Ending" /></datalist></div>}
    {error && <p role="alert" className="text-sm text-danger">{error}</p>}
    <div className="flex justify-end gap-2"><Dialog.Close asChild><button type="button" disabled={busy} className={buttonClass}>Annuler</button></Dialog.Close><button disabled={busy} className="rounded-lg bg-action px-3 py-2 text-sm disabled:opacity-50">{busy ? "Enregistrement…" : "Enregistrer"}</button></div>
  </form>;
}

function CreditRemove({ dossier, animeEntryId, staffId, onChange, credit }: Context & { credit: Credit }) {
  const [open, setOpen] = useState(false);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const started = useRef(false);
  async function remove() {
    if (started.current) return;
    started.current = true; setBusy(true); setError("");
    try { const updated = await deleteCredit(dossier.franchise.id, animeEntryId, staffId, credit.id); onChange(() => updated); setOpen(false); }
    catch (caught) { setError(mutationMessage(caught)); }
    finally { started.current = false; setBusy(false); }
  }
  return <AlertDialog.Root open={open} onOpenChange={(value) => { if (!busy) { setOpen(value); setError(""); } }}>
    <AlertDialog.Trigger asChild><IconButton icon={Trash} label={`Supprimer le crédit ${creditLabel(credit)}`} tone="danger" /></AlertDialog.Trigger>
    <AlertDialog.Portal><AlertDialog.Overlay className="fixed inset-0 z-40 bg-black/70" /><AlertDialog.Content className={dialogClass}>
      <AlertDialog.Title className="text-lg font-semibold">Supprimer ce crédit ?</AlertDialog.Title>
      <AlertDialog.Description className="mt-2 text-sm text-muted">Ce crédit sera supprimé dans tous les dossiers qui l’utilisent. La personne reste rattachée à l’œuvre et ses notes sont conservées.</AlertDialog.Description>
      <p className="mt-3 break-words text-sm font-medium">{creditLabel(credit)}</p>
      {error && <p role="alert" className="mt-2 text-sm text-danger">{error}</p>}
      <div className="mt-4 flex justify-end gap-2"><AlertDialog.Cancel asChild><button disabled={busy} className={buttonClass}>Annuler</button></AlertDialog.Cancel><AlertDialog.Action asChild><button disabled={busy} onClick={(event) => { event.preventDefault(); void remove(); }} className={`${buttonClass} border-danger text-danger`}>{busy ? "Suppression…" : "Supprimer le crédit"}</button></AlertDialog.Action></div>
    </AlertDialog.Content></AlertDialog.Portal>
  </AlertDialog.Root>;
}
