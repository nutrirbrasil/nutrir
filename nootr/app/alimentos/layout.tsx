import { pageMetadata } from "@/lib/seo";

export const metadata = pageMetadata("/alimentos");

export default function AlimentosLayout({ children }: { children: React.ReactNode }) {
  return children;
}
