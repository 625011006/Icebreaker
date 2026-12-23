import { Button } from "@/components/ui/button";
import { Notice } from "./notice";

export function SearchIsDown({ retry }: { retry: () => void }) {
  return (
    <Notice title="Search isn’t working right now">
      <p>
        This is a problem on our side, not yours. Try again in a few minutes. Anything
        you saved is safe.
      </p>
      <Button size="sm" className="mt-3" onClick={retry}>
        Try again
      </Button>
    </Notice>
  );
}
