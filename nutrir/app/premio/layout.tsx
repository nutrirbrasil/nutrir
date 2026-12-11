import type { Metadata } from "next";
import type { ReactNode } from "react";

export const metadata: Metadata = {
  title: "Seu prêmio | Nutrir",
  robots: { index: false, follow: false },
};

export default function PremioLayout({ children }: { children: ReactNode }) {
  return children;
}
