"use client";

import { StarIcon } from "lucide-react";
import { Toggle } from "@/components/ui/toggle";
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
    <Toggle
      pressed={saved}
      onPressedChange={() => toggleSaved(professor)}
      aria-label={`Save ${professor.name} for later`}
      title={saved ? "Remove from saved" : "Save for later"}
      variant={withLabel ? "outline" : "default"}
      size={withLabel ? "lg" : "default"}
    >
      <StarIcon className={saved ? "fill-current" : ""} />
      {withLabel && (saved ? "Saved" : "Save for later")}
    </Toggle>
  );
}
