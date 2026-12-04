/** Deterministic PRNG so server and client render identical demo data. */
export function mulberry32(seed: number) {
  let a = seed >>> 0;
  return function rand() {
    a = (a + 0x6d2b79f5) >>> 0;
    let t = a;
    t = Math.imul(t ^ (t >>> 15), t | 1);
    t ^= t + Math.imul(t ^ (t >>> 7), t | 61);
    return ((t ^ (t >>> 14)) >>> 0) / 4294967296;
  };
}

export type Rand = () => number;

export const pick = <T,>(r: Rand, list: readonly T[]): T => list[Math.floor(r() * list.length)];
export const between = (r: Rand, lo: number, hi: number) => lo + r() * (hi - lo);
export const intBetween = (r: Rand, lo: number, hi: number) => Math.floor(between(r, lo, hi + 1));
export const hex = (r: Rand, len: number) =>
  Array.from({ length: len }, () => Math.floor(r() * 16).toString(16)).join("");

export function weighted<T>(r: Rand, items: readonly (readonly [T, number])[]): T {
  const total = items.reduce((s, [, w]) => s + w, 0);
  let x = r() * total;
  for (const [item, w] of items) {
    x -= w;
    if (x <= 0) return item;
  }
  return items[items.length - 1][0];
}
