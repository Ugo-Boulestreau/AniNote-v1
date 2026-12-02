"use client";

import { TabNav } from "@radix-ui/themes";
import Link from "next/link";
import { usePathname } from "next/navigation";

const pages = [
  { href: "/", label: "Accueil" },
  { href: "/dossiers", label: "Dossiers" },
  { href: "/staff", label: "Staff" },
];

export function AppNavigation() {
  const pathname = usePathname();
  return <TabNav.Root size="2" aria-label="Navigation principale" className="gap-4 sm:gap-10">
    {pages.map(({ href, label }) => <TabNav.Link key={href} asChild
      active={href === "/" ? pathname === href : pathname === href || pathname.startsWith(`${href}/`)}
      className="app-navigation-link rounded-md px-4 font-medium text-muted transition-colors hover:text-main aria-[current=page]:bg-action/10 aria-[current=page]:text-accent">
      <Link href={href} prefetch={false}>{label}</Link>
    </TabNav.Link>)}
  </TabNav.Root>;
}
