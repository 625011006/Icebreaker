"use client";

import Form from "next/form";
import type { School } from "@/lib/api";

const FILTER =
  "h-10 max-w-full rounded-md border border-line bg-page px-3 text-ink";

export function SearchForm({
  interest,
  school,
  department,
  schools,
}: {
  interest: string;
  school: string;
  department: string;
  schools: School[];
}) {
  const shown = school ? schools.filter((s) => s.name === school) : schools;

  return (
    <Form action="/" key={`${interest}|${school}|${department}`}>
      <label
        htmlFor="q"
        className="font-display text-3xl font-bold tracking-tight sm:text-5xl"
      >
        I want to research
      </label>
      <div className="mt-3 flex flex-col gap-4 sm:flex-row sm:items-end">
        <input
          id="q"
          name="q"
          defaultValue={interest}
          maxLength={300}
          autoComplete="off"
          placeholder="how fast ice sheets melt"
          className="w-full min-w-0 flex-1 border-b-4 border-marker bg-transparent py-2 font-display text-2xl placeholder:text-muted/70 focus-visible:border-action focus-visible:outline-none sm:text-4xl"
        />
        <button className="h-12 shrink-0 rounded-md bg-action px-6 font-semibold text-on-action">
          Find professors
        </button>
      </div>

      <div className="mt-6 flex flex-wrap items-center gap-3 text-sm">
        {schools.length > 1 && (
          <select
            name="school"
            aria-label="School"
            defaultValue={school}
            className={FILTER}
            onChange={(e) => {
              // The chosen department may not exist in the new school.
              const form = e.currentTarget.form!;
              const other = form.elements.namedItem("department");
              if (other instanceof HTMLSelectElement) other.value = "";
              form.requestSubmit();
            }}
          >
            <option value="">All schools</option>
            {schools.map((s) => (
              <option key={s.name}>{s.name}</option>
            ))}
          </select>
        )}
        <select
          name="department"
          aria-label="Department"
          defaultValue={department}
          className={FILTER}
          onChange={(e) => e.currentTarget.form!.requestSubmit()}
        >
          <option value="">All departments</option>
          {shown.map((s) => (
            <optgroup key={s.name} label={s.name}>
              {s.departments.map((d) => (
                <option key={d}>{d}</option>
              ))}
            </optgroup>
          ))}
        </select>
      </div>
    </Form>
  );
}
