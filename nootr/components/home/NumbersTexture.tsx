// Colunas de números (kcal, macros, deltas) que sobem devagar atrás de uma seção.
// Determinístico (sem Math.random) pra o HTML do servidor e do cliente baterem.
function columnValues(seed: number, rows: number): string[] {
  const out: string[] = [];
  let x = seed;
  for (let i = 0; i < rows; i++) {
    x = (x * 1103515245 + 12345) & 0x7fffffff;
    const kind = x % 5;
    const n = (x >> 8) % 900;
    if (kind === 0) out.push(`${1400 + n} kcal`);
    else if (kind === 1) out.push(`P ${20 + (n % 60)}g`);
    else if (kind === 2) out.push(`+${40 + (n % 220)}`);
    else if (kind === 3) out.push(`−${40 + (n % 220)}`);
    else out.push(`C ${10 + (n % 90)}g`);
  }
  return out;
}

const SEEDS = [11, 23, 37, 51, 67, 83];

/**
 * `mask` apaga os números atrás do texto, que precisa continuar legível. `rows` tem que cobrir a altura da seção (cada linha tem 36px),
 * senão a coluna acaba antes do fim.
 */
export function NumbersTexture({ mask, rows = 28 }: { mask?: string; rows?: number }) {
  return (
    <div
      aria-hidden
      className="pointer-events-none absolute inset-0 flex justify-between gap-6 overflow-hidden px-4 opacity-[0.2]"
      style={{ WebkitMaskImage: mask, maskImage: mask }}
    >
      {SEEDS.map((seed, i) => {
        const col = columnValues(seed, rows);
        return (
          <div key={seed} className={`${i % 2 ? "hidden sm:block" : ""} w-24 overflow-hidden`}>
            {/* duração proporcional às linhas: a velocidade é a mesma em qualquer altura */}
            <div
              className="home-drift flex flex-col gap-5"
              style={{ animationDuration: `${((70 + i * 14) * rows) / 28}s` }}
            >
              {[...col, ...col].map((v, j) => (
                <span key={j} className="num whitespace-nowrap text-xs text-nootr-white">
                  {v}
                </span>
              ))}
            </div>
          </div>
        );
      })}
    </div>
  );
}
