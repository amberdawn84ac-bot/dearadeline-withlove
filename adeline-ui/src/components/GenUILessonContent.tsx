import { clsx } from "clsx";
import css from "./GenUIRenderer.module.css";

// ── Font / color helpers (avoid inline styles) ─────────────────────────────────

function _colorClass(color: string): string {
  const map: Record<string, string> = {
    "#2F4731": css.colorDarkGreen,
    "#991B1B": css.colorDarkRed,
    "#0C4A6E": css.colorDarkCyan,
    "#374151": css.colorGray,
    "#312E81": css.colorIndigo,
  };
  return map[color] || "";
}

// ── Lesson content renderer — paragraph-aware, Life of Fred style ────────────
// Splits content on blank lines, renders first paragraph as a large hook,
// subsequent paragraphs at a comfortable reading size with generous spacing.

export function LessonContent({
  content,
  color = "#2F4731",
}: {
  content: string;
  color?: string;
}) {
  const paragraphs = content
    .split(/\n\n+/)
    .map((p) => p.trim())
    .filter(Boolean);

  if (paragraphs.length === 0) return null;

  return (
    <div className="space-y-5">
      {paragraphs.map((para, i) => {
        // Escape raw HTML first, then apply markdown so the italic regex
        // cannot consume asterisks inside already-converted <strong> tags.
        const escaped = para
          .replace(/&/g, "&amp;")
          .replace(/</g, "&lt;")
          .replace(/>/g, "&gt;");
        const formatted = escaped
          .replace(/\*\*([^*]+?)\*\*/g, "<strong>$1</strong>")
          .replace(/\*([^*]+?)\*/g, "<em>$1</em>");

        return (
          <p
            key={i}
            className={clsx(
              i === 0 ? "text-xl leading-[1.85]" : "text-[17px] leading-[1.85]",
              css.fontBody,
              _colorClass(color)
            )}
            dangerouslySetInnerHTML={{ __html: formatted }}
          />
        );
      })}
    </div>
  );
}


