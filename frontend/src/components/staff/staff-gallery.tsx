"use client";

import { Button, Card, TextField } from "@radix-ui/themes";
import Image from "next/image";
import Link from "next/link";
import { useEffect, useId, useState } from "react";
import { StaffGalleryAdd } from "@/components/staff/staff-gallery-add";
import { listStaffGallery } from "@/lib/api/client";
import type { components } from "@/lib/api/schema";

type StaffGalleryEntry = components["schemas"]["StaffGalleryEntry"];
type LoadState =
  | { status: "loading" }
  | { status: "error"; message: string }
  | { status: "success"; members: StaffGalleryEntry[] };

function normalizeName(value: string) {
  return value.normalize("NFD").replace(/[\u0300-\u036f]/g, "").toLocaleLowerCase("fr-FR").trim();
}

export function StaffGallery() {
  const id = useId();
  const [state, setState] = useState<LoadState>({ status: "loading" });
  const [attempt, setAttempt] = useState(0);
  const [search, setSearch] = useState("");

  useEffect(() => {
    const controller = new AbortController();
    const timeout = setTimeout(() => controller.abort(), 10_000);
    let active = true;
    listStaffGallery(controller.signal)
      .then((members) => { if (active) setState({ status: "success", members }); })
      .catch((error: unknown) => {
        if (!active) return;
        const message = controller.signal.aborted ? "La lecture du staff a pris trop de temps. Réessayez."
          : error instanceof TypeError ? "L’API locale est injoignable. Vérifiez que le backend est lancé."
          : error instanceof Error ? error.message : "Impossible de lire la galerie staff.";
        setState({ status: "error", message });
      })
      .finally(() => clearTimeout(timeout));
    return () => { active = false; clearTimeout(timeout); controller.abort(); };
  }, [attempt]);

  const members = state.status === "success" ? state.members : [];
  const query = normalizeName(search);
  const visibleMembers = members.filter((member) => normalizeName(member.name).includes(query));

  return <section aria-label="Galerie du staff" className="mt-5">
    <div className="flex flex-wrap items-center gap-2">
      <label htmlFor={id} className="sr-only">Nom du membre du staff</label>
      <TextField.Root id={id} size="1" type="search" placeholder="Rechercher une personne…" value={search}
        onChange={(event) => setSearch(event.target.value)} className="w-56 max-w-full" />
      {search && <Button type="button" size="1" variant="soft" onClick={() => setSearch("")}>Réinitialiser</Button>}
      <StaffGalleryAdd onAdded={() => { setSearch(""); setAttempt((value) => value + 1); }} />
    </div>
    {state.status === "loading" && <p role="status" className="mt-4 text-muted">Chargement du staff…</p>}
    {state.status === "error" && <div className="mt-4 flex flex-wrap items-center gap-3">
      <p role="alert" className="text-danger">{state.message}</p>
      <Button type="button" size="1" variant="soft" onClick={() => { setState({ status: "loading" }); setAttempt((value) => value + 1); }}>Réessayer</Button>
    </div>}
    {state.status === "success" && members.length === 0 && <p className="mt-4 text-muted">Aucune personne enregistrée.</p>}
    {state.status === "success" && members.length > 0 && visibleMembers.length === 0 && <p role="status" className="mt-4 text-muted">Aucune personne ne correspond à cette recherche.</p>}
    <ul className="mt-4 grid grid-cols-1 gap-4 sm:grid-cols-[repeat(auto-fill,16rem)]">
      {visibleMembers.map((member) => {
        const initials = member.name.trim().split(/\s+/).slice(0, 2).map((part) => part[0]).join("").toLocaleUpperCase("fr-FR");
        const covers = member.cover_images ?? [];
        return <li key={member.id} className="min-w-0">
          <Card asChild size="1" className="group overflow-hidden p-0 transition-colors hover:bg-hover focus-visible:outline-2 focus-visible:outline-accent">
            <Link href={`/staff/${member.id}`} prefetch={false}>
              <div aria-hidden="true" className="flex h-28 overflow-hidden bg-linear-to-br from-action/25 via-control to-panel">
                {covers.length > 0 ? covers.map((src) => <StaffGalleryImage key={src} src={src} initials={initials} single={covers.length === 1} />)
                  : <span className="flex w-full items-center justify-center text-3xl font-semibold tracking-widest text-accent/70">{initials}</span>}
              </div>
              <h2 className="break-words px-3 py-2.5 text-sm font-semibold group-hover:text-accent">{member.name}</h2>
            </Link>
          </Card>
        </li>;
      })}
    </ul>
  </section>;
}

function StaffGalleryImage({ src, initials, single }: { src: string; initials: string; single: boolean }) {
  const [failed, setFailed] = useState(false);
  return <span className="relative flex min-w-0 flex-1 items-center justify-center overflow-hidden border-r border-line/40 text-xl font-semibold text-accent/70 last:border-r-0">
    {failed ? initials : <Image src={src} alt="" fill unoptimized sizes="256px" loading="lazy" referrerPolicy="no-referrer"
      className={single ? "object-contain object-center" : "object-cover object-top transition-transform group-hover:scale-105"} onError={() => setFailed(true)} />}
  </span>;
}
