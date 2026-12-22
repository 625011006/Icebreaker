export function Notice({
  title,
  children,
}: {
  title: string;
  children: React.ReactNode;
}) {
  return (
    <div className="rounded-lg border border-line bg-panel p-5">
      <p className="font-semibold">{title}</p>
      <div className="mt-1 max-w-prose text-muted">{children}</div>
    </div>
  );
}

export function Offline() {
  return (
    <Notice title="The matching engine isn’t running">
      In Terminal, go to the IceBreaker folder and run{" "}
      <code className="font-mono text-ink">python3 start.py</code>. It starts
      the engine and this website together. Then reload this page.
    </Notice>
  );
}
