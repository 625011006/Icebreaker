import Link from "next/link";
import { Notice } from "@/components/notice";

export default function NotFound() {
  return (
    <main className="mx-auto max-w-2xl px-5 py-16">
      <Notice title="This page doesn’t exist">
        <Link href="/" className="text-primary underline underline-offset-4">
          Search for a professor
        </Link>
      </Notice>
    </main>
  );
}
