"use client";

import { AlertCircle, AlertTriangle, CheckCircle2, Info } from "lucide-react";

interface SystemAlertBoxProps {
  variant: "error" | "warning" | "info" | "success";
  title: string;
  description: string;
  hint?: string;
}

const STYLES = {
  error: {
    box: "bg-red-50 border-red-300 text-red-900",
    icon: AlertCircle,
    iconColor: "text-red-600",
  },
  warning: {
    box: "bg-amber-50 border-amber-300 text-amber-950",
    icon: AlertTriangle,
    iconColor: "text-[#F5B700]",
  },
  info: {
    box: "bg-blue-50 border-blue-200 text-[#072083]",
    icon: Info,
    iconColor: "text-[#072083]",
  },
  success: {
    box: "bg-emerald-50 border-emerald-300 text-emerald-900",
    icon: CheckCircle2,
    iconColor: "text-emerald-600",
  },
};

export default function SystemAlertBox({
  variant,
  title,
  description,
  hint,
}: SystemAlertBoxProps) {
  const cfg = STYLES[variant];
  const Icon = cfg.icon;
  return (
    <div
      role="alert"
      className={`rounded-2xl border-2 px-4 py-3.5 shadow-2xs flex items-start gap-3 ${cfg.box}`}
    >
      <Icon className={`w-5 h-5 shrink-0 mt-0.5 ${cfg.iconColor}`} />
      <div className="space-y-0.5 text-xs">
        <p className="font-extrabold text-sm">{title}</p>
        <p className="leading-relaxed">{description}</p>
        {hint && <p className="text-[11px] opacity-80 font-semibold pt-0.5">Qué hacer: {hint}</p>}
      </div>
    </div>
  );
}
