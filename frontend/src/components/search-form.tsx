import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { type View, link } from "@/lib/links";
import { cn } from "@/lib/utils";

/** Large on its own, and smaller once something is open below it. */
export function SearchForm({ view }: { view: View }) {
  const small = Boolean(view.p) || view.formats;
  return (
    <form
      key={view.q}
      onSubmit={(event) => {
        event.preventDefault();
        const q = String(new FormData(event.currentTarget).get("q")).trim();
        window.location.hash = link({ ...view, q, p: "", list: "", formats: false, profile: false, me: false, matches: false });
      }}
    >
      <Label
        htmlFor="q"
        className={cn(
          !small &&
            "font-display text-3xl leading-tight font-bold tracking-tight sm:text-5xl",
        )}
      >
        I want to research
      </Label>
      <div
        className={cn(
          "flex flex-col gap-4 sm:flex-row sm:items-end",
          small ? "mt-1" : "mt-3",
        )}
      >
        <Input
          id="q"
          name="q"
          defaultValue={view.q}
          maxLength={300}
          autoComplete="off"
          placeholder="how fast ice sheets melt"
          // An underline like a highlighter's, in place of the usual box.
          className={cn(
            "h-auto flex-1 rounded-none border-0 border-b-4 border-marker px-0 font-display placeholder:text-muted-foreground/70 focus-visible:border-primary focus-visible:ring-0",
            small ? "py-1 text-xl" : "py-2 text-2xl sm:text-3xl",
          )}
        />
        <Button size={small ? "default" : "lg"}>Find professors</Button>
      </div>
    </form>
  );
}
