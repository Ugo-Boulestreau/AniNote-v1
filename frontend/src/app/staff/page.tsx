import type { Metadata } from "next";
import { StaffGallery } from "@/components/staff/staff-gallery";

export const metadata: Metadata = { title: "Staff — AniNote" };

export default function StaffPage() {
  return <main className="mx-auto max-w-[90rem] px-4 py-6 sm:px-6 sm:py-8">
    <h1 className="text-2xl font-semibold tracking-tight">Staff</h1>
    <p className="mt-2 text-muted">Les personnes, leurs crédits et vos notes associées.</p>
    <StaffGallery />
  </main>;
}
