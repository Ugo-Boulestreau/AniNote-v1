import type { SourceCategory, SourcePlatform } from "./sources";

type SourceClassification = {
  platform: SourcePlatform;
  category: SourceCategory;
  title: string;
  published_on: string | null;
};

function normalizedHost(url: URL): string {
  return url.hostname.toLowerCase().replace(/^www\./, "");
}

class SourceParser {
  readonly hosts: readonly string[] = [];
  readonly platform: SourcePlatform = "other";

  parse(url: URL): SourceClassification {
    const host = normalizedHost(url);
    const slug = url.pathname.replace(/^\/+|\/+$/g, "").split("/").pop() ?? "";
    let title = `Lien — ${host}`;
    if (slug && !/^\d+$/.test(slug)) {
      let decoded = slug;
      try { decoded = decodeURIComponent(slug); } catch { /* Conserver le chemin si l'encodage est invalide. */ }
      const words = decoded.replace(/[-_]/g, " ").trim().replace(/\s+/g, " ");
      if (words) title = `${words.charAt(0).toUpperCase()}${words.slice(1)} — ${host}`;
    }
    return { platform: this.platform, category: "unclassified", title, published_on: null };
  }
}

class XSource extends SourceParser {
  readonly hosts = ["x.com", "twitter.com", "mobile.twitter.com", "m.twitter.com"];
  readonly platform = "x";

  parse(url: URL): SourceClassification {
    const result = super.parse(url);
    if (/^\/[^/]+\/status\/\d+\/?$/.test(url.pathname) || /^\/i\/web\/status\/\d+\/?$/.test(url.pathname)) {
      const parts = url.pathname.replace(/^\/+|\/+$/g, "").split("/");
      result.category = "social_post";
      result.title = parts[0] === "i"
        ? `Publication X — ${parts.at(-1)}`
        : `Publication de @${parts[0]} — ${parts.at(-1)}`;
    }
    return result;
  }
}

class SakugaBlogSource extends SourceParser {
  readonly hosts = ["blog.sakugabooru.com"];
  readonly platform = "sakugablog";

  parse(url: URL): SourceClassification {
    const result = super.parse(url);
    const article = /^\/(\d{4})\/(\d{2})\/(?:(\d{2})\/)?[^/]+\/?$/.exec(url.pathname);
    if (article) {
      result.category = "article";
      if (article[3] !== undefined && article[1] !== "0000") {
        const value = `${article[1]}-${article[2]}-${article[3]}`;
        const date = new Date(`${value}T00:00:00Z`);
        // Date normalise certains jours impossibles : comparer aussi le résultat.
        if (!Number.isNaN(date.getTime()) && date.toISOString().slice(0, 10) === value) {
          result.published_on = value;
        }
      }
    }
    return result;
  }
}

class YouTubeSource extends SourceParser {
  readonly hosts = ["youtube.com", "m.youtube.com", "youtu.be"];
  readonly platform = "youtube";

  parse(url: URL): SourceClassification {
    const result = super.parse(url);
    if ((normalizedHost(url) === "youtu.be" && /^\/[^/]+\/?$/.test(url.pathname))
      || (url.pathname === "/watch" && url.searchParams.getAll("v").some(Boolean))
      || /^\/(shorts|live|embed)\/[^/]+\/?$/.test(url.pathname)) {
      result.category = "video";
      result.title = "Titre Vidéo";
    }
    return result;
  }
}

// Ajouter un parseur ici enregistre tous ses domaines exacts.
const sourceParsers = [new XSource(), new SakugaBlogSource(), new YouTubeSource()];
const parsersByHost = new Map(sourceParsers.flatMap((parser) => parser.hosts.map((host) => [host, parser] as const)));
const defaultParser = new SourceParser();

export function classifySource(value: string): SourceClassification | null {
  let url: URL;
  try { url = new URL(value.trim()); } catch { return null; }
  if (!["http:", "https:"].includes(url.protocol)) return null;
  return (parsersByHost.get(normalizedHost(url)) ?? defaultParser).parse(url);
}
