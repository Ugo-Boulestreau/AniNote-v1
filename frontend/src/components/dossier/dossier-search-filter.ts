import type { components } from "@/lib/api/schema";

function normalizeName(name: string) {
  return name.normalize("NFD").replace(/\p{M}/gu, "").toLocaleLowerCase("fr").trim();
}

export function filterDossiersByName(dossiers: components["schemas"]["DossierSummary"][], name: string) {
  const query = normalizeName(name);
  return dossiers.filter(({ franchise }) => normalizeName(franchise.name).includes(query));
}
