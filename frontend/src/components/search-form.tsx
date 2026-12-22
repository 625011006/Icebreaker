import Form from "next/form";
import type { View } from "@/lib/links";

/** Large on its own, and smaller once a professor is open below it. */
export function SearchForm({ view }: { view: View }) {
  const small = Boolean(view.p);
  return (
    <Form action="/" key={view.q}>
      {view.school && <input type="hidden" name="school" value={view.school} />}
      {view.department && (
        <input type="hidden" name="department" value={view.department} />
      )}
      <label
        htmlFor="q"
        className={
          small
            ? "text-sm font-semibold"
            : "font-display text-3xl font-bold tracking-tight sm:text-5xl"
        }
      >
        I want to research
      </label>
      <div
        className={`flex flex-col gap-4 sm:flex-row sm:items-end ${small ? "" : "mt-3"}`}
      >
        <input
          id="q"
          name="q"
          defaultValue={view.q}
          maxLength={300}
          autoComplete="off"
          placeholder="how fast ice sheets melt"
          className={`w-full min-w-0 flex-1 border-b-4 border-marker bg-transparent font-display placeholder:text-muted/70 focus-visible:border-action focus-visible:outline-none ${
            small ? "py-1 text-xl" : "py-2 text-2xl sm:text-3xl"
          }`}
        />
        <button
          className={`shrink-0 rounded-md bg-action font-semibold text-on-action ${
            small ? "h-10 px-4 text-sm" : "h-12 px-6"
          }`}
        >
          Find professors
        </button>
      </div>
    </Form>
  );
}
