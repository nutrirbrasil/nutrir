"use client";

import { useEffect, useState } from "react";
import { prefersReducedMotion } from "./useInView";

/** Conta de `from` até `to` quando `play` vira true; volta pra `from` quando
 * `play` volta a false (assim o mockup que reaparece conta de novo). */
export function CountUp({
  to,
  from = 0,
  play,
  duration = 1200,
  decimals = 0,
  prefix = "",
  suffix = "",
  className = "",
}: {
  to: number;
  from?: number;
  play: boolean;
  duration?: number;
  decimals?: number;
  prefix?: string;
  suffix?: string;
  className?: string;
}) {
  const [value, setValue] = useState(from);

  useEffect(() => {
    if (!play) {
      setValue(from);
      return;
    }
    if (prefersReducedMotion()) {
      setValue(to);
      return;
    }
    let raf = 0;
    const start = performance.now();
    function step(now: number) {
      const t = Math.min(1, (now - start) / duration);
      const eased = 1 - Math.pow(1 - t, 3);
      setValue(from + (to - from) * eased);
      if (t < 1) raf = requestAnimationFrame(step);
    }
    raf = requestAnimationFrame(step);
    return () => cancelAnimationFrame(raf);
  }, [play, from, to, duration]);

  const text = value.toLocaleString("pt-BR", {
    minimumFractionDigits: decimals,
    maximumFractionDigits: decimals,
  });
  return (
    <span className={className}>
      {prefix}
      {text}
      {suffix}
    </span>
  );
}
