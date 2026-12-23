import { ask } from "@/lib/api";
import { listing, professor, search, suggest } from "@/lib/profiles";
import { getStudent } from "@/lib/supabase/server";

/**
 * Passes a question from the page to the matching engine. It comes in the body of a
 * POST, not in the address, because web hosts keep addresses in their logs.
 */
export async function POST(request: Request, { params }: RouteContext<"/api/[what]">) {
  const { what } = await params;
  if (!["search", "professor", "formats", "listing", "suggest"].includes(what))
    return new Response(null, { status: 404 });
  const student = await getStudent();
  if (!student) return new Response(null, { status: 401 });
  const question = Object(await request.json().catch(() => null));
  if (what === "search") return search(question);
  if (what === "professor") return professor(question);
  if (what === "suggest") return suggest(question, student === "off" ? "" : student.id);
  if (what === "listing") return listing();
  return ask("formats", question);
}
