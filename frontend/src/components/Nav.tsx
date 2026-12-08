"use client";

import Link from "next/link";
import { usePathname } from "next/navigation";
import { useState } from "react";

const LINKS = [
  { href: "/", label: "Hotspot map" },
  { href: "/search", label: "Search" },
  { href: "/statistics", label: "Statistics" },
  { href: "/prediction", label: "Prediction" },
  { href: "/method", label: "Method & limits" },
];

export function Nav() {
  const path = usePathname();
  const [open, setOpen] = useState(false);
  const active = (href: string) => (href === "/" ? path === "/" : path.startsWith(href));

  return (
    <header className="sticky top-0 z-[1000] border-b border-slate-200 bg-white/95 backdrop-blur">
      <div className="mx-auto flex h-14 max-w-[1400px] items-center justify-between px-4">
        <Link href="/" className="flex items-center gap-2 font-semibold text-slate-900">
          <span className="grid h-7 w-7 place-items-center rounded-md bg-[#7f1d1d] text-xs font-bold text-[#fff]">GB</span>
          <span>Road Accident Hotspots</span>
        </Link>
        <nav className="ml-auto mr-2 hidden gap-1 md:flex">
          {LINKS.map((l) => (
            <Link
              key={l.href}
              href={l.href}
              className={`rounded-md px-3 py-1.5 text-sm font-medium transition ${
                active(l.href) ? "bg-slate-900 text-white" : "text-slate-600 hover:bg-slate-100 hover:text-slate-900"
              }`}
            >
              {l.label}
            </Link>
          ))}
        </nav>
        <div className="flex items-center gap-2">
          <ThemeToggle />
          <button
            type="button"
            className="rounded-md border border-slate-300 px-2.5 py-1 text-sm md:hidden"
            onClick={() => setOpen((o) => !o)}
            aria-expanded={open}
          >
            Menu
          </button>
        </div>
      </div>
      {open && (
        <nav className="border-t border-slate-200 px-4 py-2 md:hidden">
          {LINKS.map((l) => (
            <Link
              key={l.href}
              href={l.href}
              onClick={() => setOpen(false)}
              className={`block rounded-md px-3 py-2 text-sm ${active(l.href) ? "bg-slate-900 text-white" : "text-slate-700"}`}
            >
              {l.label}
            </Link>
          ))}
        </nav>
      )}
    </header>
  );
}

/** Day / night switch. The class on <html> is set before the first paint by the script in layout.tsx;
 *  the icons follow it through the dark: variant, so this component needs no state. */
function ThemeToggle() {
  const toggle = () => {
    const dark = document.documentElement.classList.toggle("dark");
    try {
      localStorage.setItem("theme", dark ? "dark" : "light");
    } catch {
      /* private mode: the choice just is not remembered */
    }
  };
  return (
    <button
      type="button"
      onClick={toggle}
      title="Day / night mode"
      aria-label="Switch between day and night mode"
      className="grid h-8 w-8 place-items-center rounded-md border border-slate-300 text-base hover:bg-slate-100"
    >
      <span className="dark:hidden" aria-hidden>
        ☾
      </span>
      <span className="hidden dark:inline" aria-hidden>
        ☀
      </span>
    </button>
  );
}
