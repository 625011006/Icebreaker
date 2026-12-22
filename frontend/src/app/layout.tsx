import type { Metadata } from "next";
import { Bricolage_Grotesque, Geist } from "next/font/google";
import Link from "next/link";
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
      className={`${body.variable} ${heading.variable} antialiased`}
    >
      <body className="font-sans">
        <div className="mx-auto max-w-5xl px-5 pb-20 sm:px-8">
          <header className="py-6">
            <Link href="/" className="font-display text-xl font-bold">
              IceBreaker
            </Link>
          </header>
          {children}
        </div>
      </body>
    </html>
  );
}
