import type { ComponentProps } from "react";
import type { LucideIcon } from "lucide-react";

type Props = Omit<ComponentProps<"button">, "children" | "aria-label"> & {
  icon: LucideIcon;
  label: string;
  tone?: "neutral" | "danger" | "accent";
};

const toneClasses = {
  neutral: "text-muted hover:text-main",
  danger: "text-danger",
  accent: "text-accent",
};

export function IconButton({ icon: Icon, label, tone = "neutral", type = "button", title, className = "", ...props }: Props) {
  return (
    <button {...props} type={type} aria-label={label} title={title ?? label}
      className={`inline-flex size-8 items-center justify-center rounded-md hover:bg-hover focus-visible:outline-2 focus-visible:outline-accent disabled:opacity-50 ${toneClasses[tone]} ${className}`}>
      <Icon size={18} aria-hidden="true" />
    </button>
  );
}
