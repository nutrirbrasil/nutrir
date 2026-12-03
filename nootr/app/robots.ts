import type { MetadataRoute } from "next";
import { headers } from "next/headers";
import { isAppHost, siteUrl } from "@/lib/site";

/** O robots.txt muda com o endereço: o site de vendas pode ser lido pelo Google,
 * o app (atrás de login) não. */
export default function robots(): MetadataRoute.Robots {
  if (isAppHost(headers().get("host") ?? "")) {
    return { rules: { userAgent: "*", disallow: "/" } };
  }
  return { rules: { userAgent: "*", allow: "/" }, sitemap: siteUrl("/sitemap.xml") };
}
