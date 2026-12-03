import type { MetadataRoute } from "next";
import { PAGES } from "@/lib/seo";
import { siteUrl } from "@/lib/site";

/** Só as páginas públicas do site de vendas entram no mapa. */
export default function sitemap(): MetadataRoute.Sitemap {
  return Object.entries(PAGES)
    .filter(([, page]) => "public" in page)
    .map(([path]) => ({
      url: siteUrl(path),
      changeFrequency: "monthly",
      priority: path === "/" ? 1 : 0.3,
    }));
}
