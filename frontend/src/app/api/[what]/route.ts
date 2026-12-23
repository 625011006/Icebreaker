import { ask } from "@/lib/api";
import { getStudent } from "@/lib/supabase/server";

/**
 * Passes a question from the page to the matching engine. It comes in the body of a
 * POST, not in the address, because web hosts keep addresses in their logs.
 */
export async function POST(request: Request, { params }: RouteContext<"/api/[what]">) {
  const { what } = await params;
  if (what !== "search" && what !== "professor" && what !== "formats") return new Response(null, { status: 404 });
  if (!(await getStudent())) return new Response(null, { status: 401 });
  const question: unknown = await request.json().catch(() => null);
  return ask(what, question);
}
