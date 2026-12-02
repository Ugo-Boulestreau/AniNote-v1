import { TextField } from "@radix-ui/themes";
import { useState, type ReactNode } from "react";
import { filterDossiersByName } from "./dossier-search-filter";
import type { components } from "@/lib/api/schema";

type DossierSummary = components["schemas"]["DossierSummary"];

export function DossierSearchField({ dossiers, children }: {
  dossiers: DossierSummary[];
  children: (search: { field: ReactNode; results: DossierSummary[]; hasQuery: boolean; clear: () => void }) => ReactNode;
}) {
  const [query, setQuery] = useState("");
  return children({
    field: <TextField.Root size="1" type="search" aria-label="Rechercher un dossier"
      placeholder="Rechercher un dossier…" value={query} onChange={(event) => setQuery(event.target.value)} />,
    results: filterDossiersByName(dossiers, query),
    hasQuery: query.length > 0,
    clear: () => setQuery(""),
  });
}
