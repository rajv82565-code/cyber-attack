import clsx from "clsx";
import type { ButtonHTMLAttributes } from "react";

type Variant = "primary" | "secondary" | "ghost" | "danger";

const styles: Record<Variant, string> = {
  primary: "bg-accent text-white hover:bg-[#2449c4] disabled:bg-slate-400",
  secondary: "bg-white text-ink border border-line hover:bg-slate-50 disabled:text-slate-400",
  ghost: "text-ink hover:bg-slate-100 disabled:text-slate-400",
  danger: "bg-rejected text-white hover:opacity-90 disabled:bg-slate-400",
};

export function Button({
  variant = "primary",
  className,
  type = "button",
  ...props
}: ButtonHTMLAttributes<HTMLButtonElement> & { variant?: Variant }) {
  return (
    <button
      type={type}
      className={clsx(
        "inline-flex items-center justify-center gap-2 rounded-md px-3 py-1.5 text-sm font-medium transition-colors disabled:cursor-not-allowed",
        styles[variant],
        className,
      )}
      {...props}
    />
  );
}
