// BlackBoard/ui/src/lib/graph/colorDim.ts
/**
 * @ai-rules
 * - Hex interpolation
 */

export const STAGE_BG_HEX = '#080d17';

export function dimHexColor(hex: string, factor = 0.78, targetHex = STAGE_BG_HEX): string {
  const parseHex = (h: string) => {
    let raw = h.replace(/^#/, '');
    if (raw.length === 3) raw = raw.split('').map(c => c + c).join('');
    if (raw.length === 8) raw = raw.slice(0, 6);
    if (raw.length !== 6 || !/^[0-9a-fA-F]{6}$/.test(raw)) return null;
    const num = parseInt(raw, 16);
    if (isNaN(num)) return null;
    return { r: (num >> 16) & 255, g: (num >> 8) & 255, b: num & 255 };
  };

  const src = parseHex(hex);
  const tgt = parseHex(targetHex) || parseHex(STAGE_BG_HEX)!;
  
  if (!src) {
    return `#${tgt.r.toString(16).padStart(2, '0')}${tgt.g.toString(16).padStart(2, '0')}${tgt.b.toString(16).padStart(2, '0')}`;
  }
  
  const f = Math.max(0, Math.min(1, factor));
  
  const r = Math.round(src.r + (tgt.r - src.r) * f);
  const g = Math.round(src.g + (tgt.g - src.g) * f);
  const b = Math.round(src.b + (tgt.b - src.b) * f);
  
  return `#${r.toString(16).padStart(2, '0')}${g.toString(16).padStart(2, '0')}${b.toString(16).padStart(2, '0')}`.toLowerCase();
}
