import { useEffect, useRef, useState } from "react";

/** Width of a container, tracked with ResizeObserver (charts render to the real pixel width). */
export function useWidth<T extends HTMLElement>(fallback = 600) {
  const ref = useRef<T>(null);
  const [width, setWidth] = useState(fallback);
  useEffect(() => {
    const el = ref.current;
    if (!el) return;
    const measure = () => setWidth(Math.max(240, Math.floor(el.getBoundingClientRect().width) || fallback));
    measure();
    if (typeof ResizeObserver === "undefined") return;
    const observer = new ResizeObserver(measure);
    observer.observe(el);
    return () => observer.disconnect();
  }, [fallback]);
  return { ref, width };
}

/** Clean axis ticks: 0, then round steps (1/2/5 x 10^n) up to >= max. */
export function niceTicks(max: number, count = 4): number[] {
  if (max <= 0) return [0, 1];
  const raw = max / count;
  const magnitude = 10 ** Math.floor(Math.log10(raw));
  const step = [1, 2, 5, 10].map((m) => m * magnitude).find((s) => s >= raw) ?? raw;
  const top = Math.ceil(max / step) * step;
  const ticks: number[] = [];
  for (let v = 0; v <= top + step / 2; v += step) ticks.push(Math.round(v * 1000) / 1000);
  return ticks;
}

export function compactTick(value: number): string {
  if (Math.abs(value) >= 1000) return `${Math.round(value / 100) / 10}K`.replace(".0K", "K");
  return String(value);
}

/** Spread labels vertically so they never overlap (keeps order, min gap in px). */
export function spreadLabels(ys: number[], minGap: number, top: number, bottom: number): number[] {
  const order = ys.map((y, i) => ({ y, i })).sort((a, b) => a.y - b.y);
  const placed: number[] = [];
  for (const item of order) {
    const prev = placed.length ? placed[placed.length - 1]! : -Infinity;
    placed.push(Math.max(item.y, prev + minGap, top));
  }
  // Push back up if we overflowed the bottom edge.
  for (let k = placed.length - 1; k >= 0; k -= 1) {
    const limit = k === placed.length - 1 ? bottom : placed[k + 1]! - minGap;
    placed[k] = Math.min(placed[k]!, limit);
  }
  const out = new Array<number>(ys.length);
  order.forEach((item, k) => {
    out[item.i] = placed[k]!;
  });
  return out;
}
