import { Badge } from "@radix-ui/themes";
import type { components } from "@/lib/api/schema";
import { dossierDocumentationStatus } from "@/lib/dossier-gallery";

export function DossierDocumentationStatus({ statuses }: {
  statuses: components["schemas"]["DocumentationStatus"][];
}) {
  const status = dossierDocumentationStatus(statuses);
  const label = status === "in_progress" ? "En cours de doc" : status === "documented" ? "Documenté" : "À documenter";
  return <Badge size="1" color={status === "in_progress" ? "amber" : status === "documented" ? "green" : "gray"} variant="soft"
    aria-label={`Documentation du dossier : ${label}`}>
    {label}
  </Badge>;
}
