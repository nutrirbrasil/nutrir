import { pageMetadata } from "@/lib/seo";

export const metadata = pageMetadata("/inicio");

export default function InicioLayout({ children }: { children: React.ReactNode }) {
  return children;
}
