/** Faixa de largura total da viewport dentro do `main` de max-w-5xl (mesmo
 * truque de largura via vw). */
export function FullBleed({
  children,
  className = "",
  id,
}: {
  children: React.ReactNode;
  className?: string;
  id?: string;
}) {
  return (
    <div id={id} className={`relative left-1/2 right-1/2 -mx-[50vw] w-screen ${className}`}>
      {children}
    </div>
  );
}
