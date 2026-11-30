/** Gradients for postcards and trip banners, picked deterministically from a name. */
export const GRADIENTS = [
  "linear-gradient(135deg, #ff3d6e 0%, #ff7a3d 55%, #ffb020 100%)",
  "linear-gradient(135deg, #00a396 0%, #3d7bff 100%)",
  "linear-gradient(135deg, #8a5cff 0%, #ff4d8d 100%)",
  "linear-gradient(135deg, #ff9a3d 0%, #ff5a36 100%)",
  "linear-gradient(135deg, #1f9d55 0%, #00a396 100%)",
  "linear-gradient(135deg, #3d7bff 0%, #8a5cff 100%)",
];

export function gradientFor(name: string | null | undefined): string {
  let hash = 0;
  for (const char of name ?? "") hash = (hash * 31 + char.charCodeAt(0)) | 0;
  return GRADIENTS[Math.abs(hash) % GRADIENTS.length]!;
}

/** A colour at reduced strength, for tinted backgrounds behind icons. */
export function tint(color: string, percent: number): string {
  return `color-mix(in oklab, ${color} ${percent}%, transparent)`;
}
