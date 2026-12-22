import type { Paper, Pieces } from "@/lib/api";

function Highlighted({ pieces }: { pieces: Pieces }) {
  return pieces.map((piece, i) =>
    piece.hit ? <mark key={i}>{piece.text}</mark> : piece.text,
  );
}

/** A paper's title, with the words that matched marked, and its year. */
export function PaperLine({ paper }: { paper: Paper }) {
  const title = <Highlighted pieces={paper.title} />;
  return (
    <>
      {paper.url ? (
        <a
          href={paper.url}
          target="_blank"
          rel="noreferrer"
          className="underline decoration-border underline-offset-4 hover:decoration-current"
        >
          {title}
        </a>
      ) : (
        title
      )}
      {paper.year && <span className="text-muted-foreground"> ({paper.year})</span>}
    </>
  );
}
