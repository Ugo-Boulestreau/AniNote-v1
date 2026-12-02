"use client";

import { Dialog, Select } from "radix-ui";
import { useEffect, useRef, useState, type SubmitEvent } from "react";

import { previewSource } from "@/lib/api/client";
import type { components } from "@/lib/api/schema";
import { SourcePreviewEditor, type SourcePreview } from "@/components/dossier/source-preview";
import { classifySource } from "@/lib/source-classification";
import { categoryLabels, platformLabels, sourceThemeSuggestions, type Source, type SourceCategory, type SourcePlatform } from "@/lib/sources";

type Props = {
  source: Source | null;
  contextLabel: string;
  onBusyChange: (busy: boolean) => void;
  onSave: (body: components["schemas"]["SourceBase"]) => Promise<void>;
};

const fieldClass = "mt-1.5 w-full rounded-lg border border-control-line bg-control px-3 py-2 text-sm text-main focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-accent disabled:opacity-50";

export function SourceForm({ contextLabel, source, onBusyChange, onSave }: Props) {
  const [fields, setFields] = useState({
    url: source?.url ?? "", title: source?.title ?? "", description: source?.description ?? "",
    platform: source?.platform ?? "other", category: source?.category ?? "unclassified",
    published_on: source?.published_on ?? "",
    source_theme: source?.source_theme ?? "",
  });
  const [classificationMessage, setClassificationMessage] = useState("");
  const [preview, setPreview] = useState<SourcePreview | null>(source?.preview ?? null);
  const [previewLoading, setPreviewLoading] = useState(false);
  const [previewMessage, setPreviewMessage] = useState("");
  const previewController = useRef<AbortController | null>(null);
  const previewRequest = useRef(0);
  const lastPreviewUrl = useRef(source?.url ?? "");
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState("");
  const classifiedUrl = useRef(source?.url ?? "");
  const saveStarted = useRef(false);
  const titleEdited = useRef(source !== null);
  const publishedOnEdited = useRef(Boolean(source?.published_on));

  useEffect(() => () => { previewRequest.current++; previewController.current?.abort(); }, []);

  function cancelPreview() {
    previewController.current?.abort();
    previewRequest.current++;
    setPreviewLoading(false);
  }

  async function loadPreview(value: string, refresh = false) {
    const url = value.trim();
    try { if (!["http:", "https:"].includes(new URL(url).protocol)) return; } catch { return; }
    cancelPreview();
    const requestId = previewRequest.current;
    const controller = new AbortController();
    previewController.current = controller;
    const timeout = setTimeout(() => controller.abort(), 12_000);
    lastPreviewUrl.current = url;
    setPreviewLoading(true); setPreviewMessage("");
    try {
      const result = await previewSource(url, controller.signal, refresh);
      if (requestId !== previewRequest.current) return;
      if (result.preview) setPreview(result.preview);
      setPreviewMessage(result.message ?? "");
      const proposedTitle = result.preview?.title;
      if (proposedTitle && !titleEdited.current) setFields((current) => ({ ...current, title: proposedTitle }));
    } catch {
      if (requestId === previewRequest.current) setPreviewMessage("Aperçu indisponible. Vous pouvez enregistrer le lien ou compléter l’aperçu manuellement.");
    } finally {
      clearTimeout(timeout);
      if (requestId === previewRequest.current) setPreviewLoading(false);
    }
  }

  function changeUrl(value: string) {
    cancelPreview(); setPreview(null); setPreviewMessage(""); lastPreviewUrl.current = "";
    classifiedUrl.current = "";
    setClassificationMessage("");
    let title = "";
    try { title = `Lien — ${new URL(value).hostname}`; } catch { /* Attendre une URL complète. */ }
    setFields((previous) => ({ ...previous, url: value, title: titleEdited.current ? previous.title : title,
      published_on: publishedOnEdited.current ? previous.published_on : "" }));
  }

  function proposeClassification(value: string) {
    const result = classifySource(value);
    if (!result) {
      setClassificationMessage("Saisissez une URL HTTP ou HTTPS valide.");
      return;
    }
    classifiedUrl.current = value.trim();
    setFields((previous) => ({ ...previous, platform: result.platform, category: result.category,
      title: titleEdited.current ? previous.title : result.title,
      published_on: publishedOnEdited.current ? previous.published_on : result.published_on ?? "" }));
    setClassificationMessage(result.category === "unclassified"
      ? "Choisissez une sous-catégorie pour ce lien." : "Classement proposé. Vous pouvez le modifier.");
  }

  async function handleSubmit(event: SubmitEvent<HTMLFormElement>) {
    event.preventDefault();
    if (saveStarted.current || !fields.title.trim()) return;
    cancelPreview();
    saveStarted.current = true;
    setSaving(true);
    onBusyChange(true);
    setError("");
    const body = { ...fields, url: fields.url.trim(), title: fields.title.trim(),
      source_theme: fields.source_theme.trim() || null, published_on: fields.published_on || null, preview };
    try {
      await onSave(body);
    } catch (caught) {
      setError(caught instanceof TypeError
        ? "L’enregistrement n’a pas pu être confirmé. Vérifiez le backend, puis actualisez la page avant de réessayer."
        : caught instanceof Error ? caught.message : "Impossible d’enregistrer ce lien.");
    } finally {
      saveStarted.current = false;
      setSaving(false);
      onBusyChange(false);
    }
  }

  const selects = [
    { id: "source-platform", label: "Provenance", value: fields.platform, options: platformLabels,
      onChange: (value: string) => setFields((previous) => ({ ...previous, platform: value as SourcePlatform })) },
    { id: "source-category", label: "Sous-catégorie", value: fields.category, options: categoryLabels,
      onChange: (value: string) => setFields((previous) => ({ ...previous, category: value as SourceCategory })) },
  ];

  return (
    <form onSubmit={handleSubmit} className="mt-4 space-y-4">
      <p className="rounded-lg border border-line bg-control px-3 py-2 text-sm text-muted">
        Contexte : <span className="font-medium text-main">{contextLabel}</span>
      </p>
      <fieldset disabled={saving} className="space-y-4 disabled:opacity-60">
        <div>
          <label htmlFor="source-url" className="text-sm font-medium">Lien</label>
          <input id="source-url" type="url" required value={fields.url} placeholder="Collez une URL…" className={fieldClass}
            aria-describedby="source-url-help source-classification"
            onChange={(event) => changeUrl(event.target.value)}
            onBlur={() => {
              if (fields.url.trim() !== classifiedUrl.current) proposeClassification(fields.url);
              if (fields.url.trim() !== lastPreviewUrl.current) void loadPreview(fields.url);
            }}
            onPaste={(event) => {
              const value = event.clipboardData.getData("text").trim();
              event.preventDefault();
              changeUrl(value);
              proposeClassification(value);
              void loadPreview(value);
            }} />
          <p id="source-url-help" className="mt-2 text-xs leading-5 text-muted">Le classement est proposé depuis l’adresse. L’aperçu est récupéré auprès du site, puis conservé avec le lien.</p>
          <button type="button" disabled={!fields.url.trim()} onClick={() => proposeClassification(fields.url)}
            className="mt-2 text-sm text-accent underline underline-offset-4 focus-visible:outline-2 focus-visible:outline-accent disabled:opacity-50">
            Proposer un classement
          </button>
          <p id="source-classification" role="status" className="mt-2 text-sm text-muted">{classificationMessage}</p>
        </div>
        <SourcePreviewEditor url={fields.url.trim()} preview={preview} loading={previewLoading} message={previewMessage}
          onLoad={() => void loadPreview(fields.url, true)} onChange={(value) => { cancelPreview(); setPreview(value); setPreviewMessage(""); }} />
        <div>
          <label htmlFor="source-title" className="text-sm font-medium">Titre <span className="font-normal text-muted">(généré automatiquement, modifiable)</span></label>
          <input id="source-title" required value={fields.title} onChange={(event) => {
            titleEdited.current = Boolean(event.target.value.trim());
            setFields({ ...fields, title: event.target.value });
          }} className={fieldClass} />
        </div>
        <div className="grid gap-4 sm:grid-cols-2">
          {selects.map((select) => (
            <div key={select.id}>
              <label id={`${select.id}-label`} htmlFor={select.id} className="text-sm font-medium">{select.label}</label>
              <Select.Root value={select.value} onValueChange={select.onChange} disabled={saving}>
                <Select.Trigger id={select.id} aria-labelledby={`${select.id}-label`} className={`${fieldClass} flex items-center justify-between gap-3`}>
                  <Select.Value /><Select.Icon aria-hidden>⌄</Select.Icon>
                </Select.Trigger>
                <Select.Portal>
                  <Select.Content position="popper" sideOffset={5} className="z-50 max-h-64 w-(--radix-select-trigger-width) overflow-auto rounded-lg border border-control-line bg-control p-1 shadow-xl">
                    <Select.Viewport>
                      {Object.entries(select.options).map(([value, label]) => (
                        <Select.Item key={value} value={value} className="cursor-pointer rounded-md px-3 py-2.5 text-sm outline-none data-highlighted:bg-hover data-highlighted:text-accent">
                          <Select.ItemText>{label}</Select.ItemText>
                        </Select.Item>
                      ))}
                    </Select.Viewport>
                  </Select.Content>
                </Select.Portal>
              </Select.Root>
            </div>
          ))}
        </div>
        <div>
          <label htmlFor="source-theme" className="text-sm font-medium">Thème de la source <span className="font-normal text-muted">(facultatif)</span></label>
          <input id="source-theme" list="source-theme-suggestions" value={fields.source_theme}
            onChange={(event) => setFields({ ...fields, source_theme: event.target.value })}
            placeholder="Industrie, Narration, Mise en scène…" className={fieldClass} />
          <datalist id="source-theme-suggestions">
            {sourceThemeSuggestions.map((theme) => <option key={theme} value={theme} />)}
          </datalist>
        </div>
        <div>
          <label htmlFor="source-description" className="text-sm font-medium">Description <span className="font-normal text-muted">(facultative)</span></label>
          <textarea id="source-description" rows={2} value={fields.description} onChange={(event) => setFields({ ...fields, description: event.target.value })} className={fieldClass} />
        </div>
        <div>
          <label htmlFor="source-published" className="text-sm font-medium">Date de publication <span className="font-normal text-muted">(facultative)</span></label>
          <input id="source-published" type="date" value={fields.published_on} onChange={(event) => {
            publishedOnEdited.current = true;
            setFields({ ...fields, published_on: event.target.value });
          }} className={fieldClass} />
        </div>
      </fieldset>
      {error && <p role="alert" className="text-sm leading-6 text-danger">{error}</p>}
      <div className="flex flex-wrap justify-end gap-3 border-t border-line pt-4">
        <Dialog.Close asChild><button type="button" disabled={saving} className="rounded-lg border border-control-line px-4 py-2.5 text-sm hover:bg-hover disabled:opacity-50">Annuler</button></Dialog.Close>
        <button type="submit" disabled={saving || !fields.title.trim() || !fields.url.trim()}
          className="rounded-lg bg-action px-4 py-2.5 text-sm font-semibold text-main hover:bg-action-hover focus-visible:outline-2 focus-visible:outline-offset-4 focus-visible:outline-accent disabled:opacity-50">
          {saving ? "Enregistrement…" : "Enregistrer le lien"}
        </button>
      </div>
    </form>
  );
}
