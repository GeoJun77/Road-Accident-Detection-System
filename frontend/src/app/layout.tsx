import type { Metadata } from "next";
import { Geist, Geist_Mono } from "next/font/google";
import "leaflet/dist/leaflet.css";
import "./globals.css";
import { Nav } from "@/components/Nav";
import { MetaProvider } from "@/lib/meta";

const geistSans = Geist({ variable: "--font-geist-sans", subsets: ["latin"] });
const geistMono = Geist_Mono({ variable: "--font-geist-mono", subsets: ["latin"] });

export const metadata: Metadata = {
  title: "Road Accident Hotspots · Great Britain",
  description:
    "Where road collisions concentrate in Great Britain: 10,000+ hotspots found in 1.25 million STATS19 " +
    "collisions (2015-2025), spatial search, statistics and severity prediction.",
};

// Runs before the first paint so a night-mode visitor never sees a white flash: stored choice first,
// otherwise the device setting.
const THEME_SCRIPT = `try{var t=localStorage.getItem("theme");if(t==="dark"||(!t&&matchMedia("(prefers-color-scheme: dark)").matches))document.documentElement.classList.add("dark")}catch(e){}`;

export default function RootLayout({ children }: LayoutProps<"/">) {
  return (
    <html
      lang="en"
      className={`${geistSans.variable} ${geistMono.variable} h-full antialiased`}
      suppressHydrationWarning // the theme script adds "dark" before React hydrates
    >
      <head>
        <script dangerouslySetInnerHTML={{ __html: THEME_SCRIPT }} />
      </head>
      <body className="flex min-h-full flex-col bg-slate-50 text-slate-900">
        <MetaProvider>
          <Nav />
          <main className="mx-auto w-full max-w-[1400px] flex-1 px-4 py-6">{children}</main>
        </MetaProvider>
        <footer className="border-t border-slate-200 bg-white py-4 text-center text-xs text-slate-500">
          Data: STATS19 road safety data, Department for Transport, Open Government Licence v3.0 · Riga Technical
          University, Information Retrieval course project ·{" "}
          <a className="underline" href="https://github.com/GeoJun77/Road-Accident-Detection-System">
            source code
          </a>
        </footer>
      </body>
    </html>
  );
}
