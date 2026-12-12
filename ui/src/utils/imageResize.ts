// BlackBoard/ui/src/utils/imageResize.ts
// @ai-rules:
// 1. [Constraint]: <= 100 lines. Client-side image resize preserving GIF animation (<=1MB) and PNG/WebP alpha.
// 2. [Pattern]: Falls back to JPEG quality steps only when lossless PNG/WebP exceeds maxSizeBytes.
/**
 * Resize an image file to fit within maxDimension pixels on the longest edge.
 * Preserves small GIFs and PNG/WebP transparency when within maxSizeBytes.
 */
const MAX_GIF_RAW_BYTES = 1_048_576;

function encodeCanvas(canvas: HTMLCanvasElement, mime: string, maxSizeBytes: number): string | null {
  if (mime === 'image/png' || mime === 'image/webp') {
    const lossless = canvas.toDataURL(mime);
    if (lossless.length <= maxSizeBytes) return lossless;
  }
  const q85 = canvas.toDataURL('image/jpeg', 0.85);
  if (q85.length <= maxSizeBytes) return q85;
  const q60 = canvas.toDataURL('image/jpeg', 0.6);
  return q60.length <= maxSizeBytes ? q60 : null;
}

export function resizeImage(
  file: File,
  maxDimension: number = 1024,
  maxSizeBytes: number = 1_400_000,
): Promise<string | null> {
  return new Promise((resolve) => {
    const reader = new FileReader();
    reader.onload = () => {
      const result = typeof reader.result === 'string' ? reader.result : null;
      if (!result) { resolve(null); return; }
      if (file.type === 'image/gif' && file.size <= MAX_GIF_RAW_BYTES) {
        resolve(result.length <= maxSizeBytes ? result : null);
        return;
      }
      const img = new Image();
      img.onload = () => {
        let { width, height } = img;
        if (width > maxDimension || height > maxDimension) {
          const ratio = Math.min(maxDimension / width, maxDimension / height);
          width = Math.round(width * ratio);
          height = Math.round(height * ratio);
        }
        const canvas = document.createElement('canvas');
        canvas.width = width;
        canvas.height = height;
        const ctx = canvas.getContext('2d');
        if (!ctx) { resolve(null); return; }
        ctx.drawImage(img, 0, 0, width, height);
        resolve(encodeCanvas(canvas, file.type, maxSizeBytes));
      };
      img.onerror = () => resolve(null);
      img.src = result;
    };
    reader.onerror = () => resolve(null);
    reader.readAsDataURL(file);
  });
}
