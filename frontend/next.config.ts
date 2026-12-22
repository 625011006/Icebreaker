import type { NextConfig } from "next";
import { SUPABASE_KEY, SUPABASE_URL, settingsProblem } from "./src/lib/supabase/keys";

const problem = settingsProblem(SUPABASE_URL, SUPABASE_KEY);
if (problem) {
  console.error(
    `\nThe website can't start. In frontend/.env.local: ${problem}\n` +
      "docs/SUPABASE_SETUP.md shows where to find both values.\n",
  );
  process.exit(1);
}

const nextConfig: NextConfig = {
  /* config options here */
};

export default nextConfig;
