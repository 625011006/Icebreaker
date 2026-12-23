import type { Metadata } from "next";
import { Bricolage_Grotesque, Geist } from "next/font/google";
import { THEME_SCRIPT } from "@/lib/theme";
import "./globals.css";

const body = Geist({ variable: "--font-body", subsets: ["latin"] });
const heading = Bricolage_Grotesque({
  variable: "--font-heading",
  subsets: ["latin"],
});

export const metadata: Metadata = {
  title: { default: "IceBreaker", template: "%s | IceBreaker" },
  description:
    "Find UCI professors whose papers match what you want to research, and draft a first email.",
};

export default function RootLayout({ children }: LayoutProps<"/">) {
  return (
    <html
      lang="en"
      // The script below sets data-theme before React sees the page.
      suppressHydrationWarning
      className={`${body.variable} ${heading.variable} antialiased`}
    >
      <head>
        <script dangerouslySetInnerHTML={{ __html: THEME_SCRIPT }} />
      </head>
      <body className="font-sans">{children}</body>
    </html>
  );
}
