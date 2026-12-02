"use client";

import Image from "next/image";
import { Collapsible } from "radix-ui";
import { useState } from "react";
import type { components } from "@/lib/api/schema";

export type SourcePreview = components["schemas"]["SourcePreview"];

export function SourcePreviewContent({ preview }: { preview: SourcePreview }) {
  const [failedImage, setFailedImage] = useState<string | null>(null);
  // Certains sites répètent ce libellé dans leurs métadonnées.
  const description = preview.description.replace(/(?:\s+Read More){2,}\s*$/i, " Read More");
  return <div className="mt-2 flex items-start gap-3">
    <div className="min-w-0 flex-1">
      {(preview.author || preview.site_name) && <p className="break-words text-xs font-medium text-accent">{[preview.author, preview.site_name].filter(Boolean).join(" · ")}</p>}
      {preview.title && <p className="mt-1 line-clamp-2 break-words text-sm font-medium">{preview.title}</p>}
      {description && <p className="mt-1 line-clamp-3 whitespace-pre-wrap break-words text-sm text-muted">{description}</p>}
    </div>
    {preview.image_url && preview.image_url !== failedImage && <a href={preview.url} target="_blank" rel="noopener noreferrer" className="shrink-0">
      <Image src={preview.image_url} alt={preview.title ? `Aperçu : ${preview.title}` : "Image de l’aperçu"} width={96} height={72}
        unoptimized loading="lazy" referrerPolicy="no-referrer" className="h-12 w-16 rounded-md object-cover sm:h-18 sm:w-24" onError={() => setFailedImage(preview.image_url ?? null)} />
    </a>}
  </div>;
}

export function SourcePreviewEditor({ url, preview, loading, message, onLoad, onChange }: {
  url: string; preview: SourcePreview | null; loading: boolean; message: string;
  onLoad: () => void; onChange: (preview: SourcePreview | null) => void;
}) {
  function change(key: "title" | "description" | "author" | "image_url", value: string) {
    onChange({ title: "", description: "", author: "", site_name: "", ...preview, url,
      [key]: key === "image_url" ? value.trim() || null : value });
  }
  const fieldClass = "mt-1 w-full rounded-lg border border-control-line bg-control px-3 py-2 text-sm";
  return <section aria-label="Aperçu du lien" className="border-y border-line py-3">
    <div className="flex flex-wrap items-center justify-between gap-2">
      <p className="text-sm font-medium">Aperçu du contenu</p>
      <button type="button" disabled={loading || !url.trim()} onClick={onLoad} className="text-sm text-accent underline disabled:opacity-50">{loading ? "Chargement…" : preview ? "Actualiser l’aperçu" : "Charger l’aperçu"}</button>
    </div>
    {message && <p role="status" className="mt-2 text-xs text-muted">{message}</p>}
    {preview && <SourcePreviewContent preview={preview} />}
    <Collapsible.Root className="mt-2">
      <Collapsible.Trigger className="text-xs text-accent underline">Personnaliser l’aperçu</Collapsible.Trigger>
      <Collapsible.Content className="mt-2 space-y-2">
        <label className="block text-sm">Titre de l’aperçu<input value={preview?.title ?? ""} maxLength={300} onChange={(e) => change("title", e.target.value)} className={fieldClass} /></label>
        <label className="block text-sm">Auteur<input value={preview?.author ?? ""} maxLength={200} onChange={(e) => change("author", e.target.value)} className={fieldClass} /></label>
        <label className="block text-sm">Extrait<textarea value={preview?.description ?? ""} maxLength={1000} rows={3} onChange={(e) => change("description", e.target.value)} className={fieldClass} /></label>
        <label className="block text-sm">URL de l’image<input type="url" value={preview?.image_url ?? ""} onChange={(e) => change("image_url", e.target.value)} className={fieldClass} /></label>
        {preview && <button type="button" className="text-xs text-danger underline" onClick={() => onChange(null)}>Retirer l’aperçu</button>}
      </Collapsible.Content>
    </Collapsible.Root>
  </section>;
}
