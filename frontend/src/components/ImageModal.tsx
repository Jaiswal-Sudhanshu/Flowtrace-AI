import { useEffect, useState } from "react";
import { RotateCcw, X, ZoomIn, ZoomOut } from "lucide-react";

interface Props {
  src: string | null;
  title: string;
  onClose: () => void;
}

export function ImageModal({ src, title, onClose }: Props) {
  const [zoom, setZoom] = useState(1);

  useEffect(() => {
    if (!src) return;
    setZoom(1);
    const onKey = (e: KeyboardEvent) => {
      if (e.key === "Escape") onClose();
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [src, onClose]);

  if (!src) return null;

  return (
    <div
      className="fixed inset-0 z-50 flex items-center justify-center bg-black/80 backdrop-blur-sm p-4"
      onClick={onClose}
    >
      <div
        className="w-full max-w-6xl max-h-[92vh] flex flex-col rounded-xl border border-[#27272A] bg-[#121214] shadow-2xl overflow-hidden"
        onClick={(e) => e.stopPropagation()}
      >
        <div className="flex items-center justify-between px-4 py-3 border-b border-[#27272A] bg-[#16161A]">
          <div className="text-xs font-mono text-[#E4E4E7] truncate">{title}</div>
          <div className="flex items-center gap-2">
            <button
              type="button"
              onClick={() => setZoom((z) => Math.max(0.5, Number((z - 0.25).toFixed(2))))}
              className="p-1.5 rounded border border-[#27272A] text-zinc-300 hover:bg-[#1C1C21]"
              title="Zoom out"
            >
              <ZoomOut className="h-4 w-4" />
            </button>
            <span className="text-xs font-mono text-[#818CF8] w-12 text-center">
              {Math.round(zoom * 100)}%
            </span>
            <button
              type="button"
              onClick={() => setZoom((z) => Math.min(3.0, Number((z + 0.25).toFixed(2))))}
              className="p-1.5 rounded border border-[#27272A] text-zinc-300 hover:bg-[#1C1C21]"
              title="Zoom in"
            >
              <ZoomIn className="h-4 w-4" />
            </button>
            <button
              type="button"
              onClick={() => setZoom(1)}
              className="p-1.5 rounded border border-[#27272A] text-zinc-300 hover:bg-[#1C1C21]"
              title="Reset zoom"
            >
              <RotateCcw className="h-4 w-4" />
            </button>
            <button
              type="button"
              onClick={onClose}
              className="p-1.5 rounded border border-[#27272A] text-zinc-300 hover:bg-rose-950/40 hover:text-rose-200"
              title="Close (Esc)"
            >
              <X className="h-4 w-4" />
            </button>
          </div>
        </div>
        <div className="flex-1 overflow-auto p-6 bg-[#0A0A0B] flex items-center justify-center">
          <img
            src={src}
            alt={title}
            style={{ transform: `scale(${zoom})`, transformOrigin: "center center" }}
            className="max-w-full rounded border border-[#27272A] bg-white transition-transform duration-150"
          />
        </div>
      </div>
    </div>
  );
}
