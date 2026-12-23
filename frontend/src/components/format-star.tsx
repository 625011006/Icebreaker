"use client";

import { StarIcon } from "lucide-react";
import { Toggle } from "@/components/ui/toggle";
import { formatTitle, toggleFormat, useStarredFormats } from "@/lib/starred-formats";

export function FormatStar({
  name,
  withLabel = false,
}: {
  name: string;
  withLabel?: boolean;
}) {
  const starred = useStarredFormats().includes(name);
  return (
    <Toggle
      pressed={starred}
      onPressedChange={() => toggleFormat(name)}
      aria-label={`Star the format “${formatTitle(name)}”`}
      title={starred ? "Remove from your starred formats" : "Start new drafts in this format"}
      variant={withLabel ? "outline" : "default"}
    >
      <StarIcon className={starred ? "fill-current" : ""} />
      {withLabel && (starred ? "Starred" : "Star this format")}
    </Toggle>
  );
}
