// ui/src/components/approval/ApprovalWriteInBox.tsx
// @ai-rules:
// 1. [Constraint]: Component must be <= 100 lines.
// 2. [Pattern]: Provide textarea + clipboard screenshot paste preview; never fall back to raw FileReader when resizeImage returns null.

import { useState } from 'react';
import { resizeImage } from '../../utils/imageResize';

interface Props {
  text: string;
  setText: (v: string) => void;
  image: string | null;
  setImage: (v: string | null) => void;
  disabled: boolean;
}

export function ApprovalWriteInBox({ text, setText, image, setImage, disabled }: Props) {
  const [pasteError, setPasteError] = useState<string | null>(null);

  const handlePaste = async (e: React.ClipboardEvent<HTMLTextAreaElement>) => {
    const items = e.clipboardData.items;
    for (let i = 0; i < items.length; i++) {
      if (items[i].type.indexOf('image') !== -1) {
        const file = items[i].getAsFile();
        if (file) {
          e.preventDefault();
          const resized = await resizeImage(file, 1024, 1_400_000);
          if (resized) {
            setPasteError(null);
            setImage(resized);
          } else {
            setPasteError('Image exceeds 1.4 MB limit even after resize.');
          }
          return;
        }
      }
    }
  };

  return (
    <div style={{ marginTop: 8, display: 'flex', flexDirection: 'column', gap: 8 }}>
      <textarea
        value={text}
        onChange={(e) => setText(e.target.value)}
        onPaste={handlePaste}
        disabled={disabled}
        placeholder="Provide instructions..."
        style={{ width: '100%', height: 60, padding: 8, borderRadius: 4, border: '1px solid #475569', background: '#1e293b', color: '#f8fafc', fontSize: 13, resize: 'vertical' }}
      />
      {pasteError && (
        <div style={{ display: 'flex', alignItems: 'center', justifyContent: 'space-between', gap: 8, padding: '4px 8px', borderRadius: 4, background: 'rgba(239, 68, 68, 0.12)', border: '1px solid rgba(239, 68, 68, 0.4)', color: '#f87171', fontSize: 12 }}>
          <span>{pasteError}</span>
          <button type="button" aria-label="Dismiss error" onClick={() => setPasteError(null)} style={{ background: 'transparent', border: 'none', color: '#f87171', cursor: 'pointer', padding: '0 4px' }}>×</button>
        </div>
      )}
      {image && (
        <div style={{ position: 'relative', display: 'inline-block', width: 'fit-content' }}>
          <img src={image} alt="Pasted attachment" style={{ maxHeight: 150, borderRadius: 4, border: '1px solid #475569' }} />
          <button
            type="button"
            aria-label="Remove attachment image"
            onClick={() => setImage(null)}
            style={{ position: 'absolute', top: 4, right: 4, background: '#ef4444', color: 'white', border: 'none', borderRadius: '50%', width: 20, height: 20, cursor: 'pointer', display: 'flex', alignItems: 'center', justifyContent: 'center' }}
          >
            ×
          </button>
        </div>
      )}
    </div>
  );
}
