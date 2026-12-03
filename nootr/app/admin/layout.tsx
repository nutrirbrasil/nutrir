import { pageMetadata } from "@/lib/seo";

export const metadata = pageMetadata("/admin");

export default function AdminLayout({ children }: { children: React.ReactNode }) {
  return children;
}
