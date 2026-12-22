"use client";

import { type SavedProfessor, toggleSaved, useSaved } from "@/lib/saved";

export function StarButton({
  professor,
  withLabel = false,
}: {
  professor: SavedProfessor;
  withLabel?: boolean;
}) {
  const saved = useSaved().some((s) => s.id === professor.id);
  return (
    <button
      type="button"
      aria-pressed={saved}
      aria-label={`Save ${professor.name} for later`}
      title={saved ? "Remove from saved" : "Save for later"}
      onClick={() => toggleSaved(professor)}
      className={`flex shrink-0 items-center gap-2 rounded-md hover:text-action ${
        saved ? "text-action" : "text-muted"
      } ${withLabel ? "h-10 border border-line px-4 font-semibold" : "p-2.5"}`}
    >
      <svg
        viewBox="0 0 24 24"
        className="size-5"
        fill={saved ? "currentColor" : "none"}
        stroke="currentColor"
        strokeWidth="1.75"
        strokeLinejoin="round"
        aria-hidden="true"
      >
        <path d="m12 3 2.8 5.7 6.2.9-4.5 4.4 1.1 6.2-5.6-3-5.6 3 1.1-6.2L3 9.6l6.2-.9z" />
      </svg>
      {withLabel && (saved ? "Saved" : "Save for later")}
    </button>
  );
}
