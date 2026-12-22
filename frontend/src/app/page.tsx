import { Home } from "@/components/home";
import { SignIn } from "@/components/sign-in";
import { getStudent } from "@/lib/supabase/server";

export default async function Page({ searchParams }: PageProps<"/">) {
  const student = await getStudent();
  if (student) return <Home student={student} />;
  return <SignIn failed={(await searchParams).signin === "failed"} />;
}
