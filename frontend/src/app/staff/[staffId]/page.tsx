import Link from "next/link";
import { notFound } from "next/navigation";
import { StaffView } from "@/components/staff/staff-view";

export default async function StaffPage({ params }: PageProps<"/staff/[staffId]">) {
  const { staffId } = await params;
  const id = Number(staffId);
  if (!/^\d+$/.test(staffId) || !Number.isSafeInteger(id) || id < 1) notFound();

  return <main className="mx-auto max-w-[90rem] px-4 py-6 sm:px-6 sm:py-8">
    <Link href="/staff" prefetch={false} className="text-sm font-medium text-accent underline underline-offset-4">Retour au staff</Link>
    <StaffView key={id} staffId={id} />
  </main>;
}
