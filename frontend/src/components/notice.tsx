import { Alert, AlertDescription, AlertTitle } from "@/components/ui/alert";

export function Notice({
  title,
  children,
}: {
  title: string;
  children: React.ReactNode;
}) {
  return (
    <Alert role="note" className="p-5">
      <AlertTitle>{title}</AlertTitle>
      <AlertDescription>{children}</AlertDescription>
    </Alert>
  );
}

export function Offline() {
  return (
    <Notice title="The matching engine isn’t running">
      In Terminal, go to the IceBreaker folder and run{" "}
      <code className="font-mono text-foreground">python3 start.py</code>. It starts
      the engine and this website together. Then reload this page.
    </Notice>
  );
}
