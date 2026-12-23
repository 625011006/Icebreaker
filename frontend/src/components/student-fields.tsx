"use client";

import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import {
  Select,
  SelectContent,
  SelectItem,
  SelectTrigger,
  SelectValue,
} from "@/components/ui/select";
import { MAJORS, UNDECLARED } from "@/lib/majors";
import { LONGEST, type StudentProfile, YEARS } from "@/lib/student-profile";

type Fields = Pick<StudentProfile, "major" | "year" | "interests">;

/** Major, year and interests, in the welcome step and on the profile page. */
export function StudentFields({
  fields,
  onChange,
}: {
  fields: Fields;
  onChange: (part: Partial<Fields>) => void;
}) {
  return (
    <>
      <div className="space-y-2">
        <Label htmlFor="major">Major</Label>
        <Select value={fields.major} onValueChange={(major) => onChange({ major })}>
          <SelectTrigger id="major" className="w-full">
            <SelectValue placeholder="Pick your major" />
          </SelectTrigger>
          <SelectContent>
            <SelectItem value={UNDECLARED}>Undeclared, or not in this list</SelectItem>
            {Object.keys(MAJORS).map((major) => (
              <SelectItem key={major} value={major}>
                {major}
              </SelectItem>
            ))}
          </SelectContent>
        </Select>
      </div>
      <div className="space-y-2">
        <Label htmlFor="year">Year</Label>
        <Select
          value={fields.year}
          onValueChange={(year) => onChange({ year: year as Fields["year"] })}
        >
          <SelectTrigger id="year" className="w-full">
            <SelectValue placeholder="Pick your year" />
          </SelectTrigger>
          <SelectContent>
            {Object.entries(YEARS).map(([value, label]) => (
              <SelectItem key={value} value={value}>
                {label}
              </SelectItem>
            ))}
          </SelectContent>
        </Select>
      </div>
      <div className="space-y-2">
        <Label htmlFor="interests">
          What are you curious about?{" "}
          <span className="font-normal text-muted-foreground">Optional</span>
        </Label>
        <Input
          id="interests"
          autoComplete="off"
          maxLength={LONGEST.interests}
          placeholder="how fast ice sheets melt"
          aria-describedby="interests-hint"
          value={fields.interests}
          onChange={(event) => onChange({ interests: event.target.value })}
        />
        <p id="interests-hint" className="text-sm text-muted-foreground">
          A topic finds closer matches than a major alone.
        </p>
      </div>
    </>
  );
}
