/**
 * The name beside an ice cube with a corner broken off, in the school's colours from
 * globals.css. The browser tab has its own copy: src/app/icon.svg and favicon.ico.
 */
export function Logo() {
  return (
    <span className="flex w-fit items-center gap-2 font-display text-xl font-bold text-school">
      <svg viewBox="0 0 32 32" aria-hidden="true" className="size-8 shrink-0">
        <path
          className="fill-school"
          d="M8 5h9l-1.5 5 5.5 1 1 5.5 5-1.5v9a6 6 0 0 1-6 6H8a6 6 0 0 1-6-6V11a6 6 0 0 1 6-6Z"
        />
        <path className="fill-school-accent" d="M20 2h5a5 5 0 0 1 5 5v5l-5 1.5L24 8l-5.5-1Z" />
        <g className="fill-white">
          <circle cx="9.5" cy="18" r="1.9" />
          <circle cx="17.5" cy="18" r="1.9" />
        </g>
        <path
          className="fill-none stroke-white"
          strokeWidth="2.2"
          strokeLinecap="round"
          d="M9.5 22.5c1.8 2.8 6.2 2.8 8 0"
        />
      </svg>
      {/* The narrowest phones only have room for the picture beside the account button. */}
      <span className="max-[22rem]:sr-only">IceBreaker</span>
    </span>
  );
}
