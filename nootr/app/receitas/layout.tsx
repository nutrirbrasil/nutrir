import { pageMetadata } from "@/lib/seo";

export const metadata = pageMetadata("/receitas");

export default function ReceitasLayout({ children }: { children: React.ReactNode }) {
  return children;
}
