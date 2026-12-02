import { Badge } from "@radix-ui/themes";
import Image from "next/image";
import { useState, type ReactNode } from "react";

import { animeTitle } from "@/lib/anime";
import type { components } from "@/lib/api/schema";

type AnimeResultProps = {
  anime: Pick<components["schemas"]["AnimeListItem"], "title" | "cover_image" | "status">;
  detail: string;
  action?: ReactNode;
  muted?: boolean;
};

export function AnimeResult({ anime, detail, action, muted = false }: AnimeResultProps) {
  const [failedSrc, setFailedSrc] = useState<string>();
  const title = animeTitle(anime.title);
  const src = anime.cover_image;
  const frameClass = "h-24 w-16 shrink-0 rounded-md border border-line bg-control";

  return <li className="flex items-center gap-3 py-3">
    {src && src !== failedSrc
      ? <Image src={src} alt={`Affiche de ${title}`} width={64} height={96}
          unoptimized loading="lazy" referrerPolicy="no-referrer" onError={() => setFailedSrc(src)}
          className={`${frameClass} object-cover${muted ? " grayscale opacity-60" : ""}`} />
      : <div className={`${frameClass} flex items-center justify-center p-1 text-center text-xs text-muted`}>Sans affiche</div>}
    <div className="flex min-w-0 flex-1 flex-wrap items-center justify-between gap-3">
      <div className="min-w-0">
        <div className="flex min-w-0 flex-wrap items-center gap-x-2 gap-y-1">
          <p className={`min-w-0 break-words font-medium${muted ? " text-muted" : ""}`}>{title}</p>
          {anime.status === "RELEASING" && <Badge size="1" color="green" variant="soft">En cours de diffusion</Badge>}
        </div>
        <p className="text-sm text-muted">{detail}</p>
      </div>
      {action}
    </div>
  </li>;
}
