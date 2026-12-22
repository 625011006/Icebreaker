import Link from "next/link";
import { Notice } from "@/components/notice";

export default function NotFound() {
  return (
    <Notice title="This page doesn’t exist">
      <Link href="/" className="text-action underline underline-offset-4">
        Search for a professor
      </Link>
    </Notice>
  );
}
