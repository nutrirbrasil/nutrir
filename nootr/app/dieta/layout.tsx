import { pageMetadata } from "@/lib/seo";

export const metadata = pageMetadata("/dieta");

export default function DietaLayout({ children }: { children: React.ReactNode }) {
  return children;
}
