import React, { createContext, useCallback, useContext, useState } from "react";
import { CheckCircle2, AlertTriangle, Info, X } from "lucide-react";
import { cn } from "./utils";

interface ToastItem {
  id: string;
  title: string;
  variant: "success" | "error" | "info";
}

interface ToastContextValue {
  pushToast: (title: string, variant?: ToastItem["variant"]) => void;
}

const ToastContext = createContext<ToastContextValue | undefined>(undefined);

export function ToastProvider({ children }: { children: React.ReactNode }) {
  const [toasts, setToasts] = useState<ToastItem[]>([]);

  const pushToast = useCallback((title: string, variant: ToastItem["variant"] = "info") => {
    const id = `${Date.now()}-${Math.random().toString(36).slice(2, 6)}`;
    setToasts((prev) => [...prev, { id, title, variant }]);
    setTimeout(() => {
      setToasts((prev) => prev.filter((t) => t.id !== id));
    }, 4200);
  }, []);

  return (
    <ToastContext.Provider value={{ pushToast }}>
      {children}
      <div className="fixed bottom-4 right-4 z-50 flex flex-col gap-2 max-w-sm">
        {toasts.map((t) => (
          <div
            key={t.id}
            role="status"
            className={cn(
              "flex items-center gap-2.5 rounded-lg border px-4 py-3 text-sm shadow-lg backdrop-blur",
              t.variant === "success" && "border-emerald-500/40 bg-emerald-950/90 text-emerald-100",
              t.variant === "error" && "border-rose-500/40 bg-rose-950/90 text-rose-100",
              t.variant === "info" && "border-sky-500/40 bg-slate-900/95 text-slate-100"
            )}
          >
            {t.variant === "success" && <CheckCircle2 className="h-4 w-4 text-emerald-400 shrink-0" />}
            {t.variant === "error" && <AlertTriangle className="h-4 w-4 text-rose-400 shrink-0" />}
            {t.variant === "info" && <Info className="h-4 w-4 text-sky-400 shrink-0" />}
            <span className="flex-1">{t.title}</span>
            <button
              aria-label="Dismiss notification"
              onClick={() => setToasts((prev) => prev.filter((x) => x.id !== t.id))}
              className="opacity-70 hover:opacity-100"
            >
              <X className="h-3.5 w-3.5" />
            </button>
          </div>
        ))}
      </div>
    </ToastContext.Provider>
  );
}

export function useToast() {
  const ctx = useContext(ToastContext);
  if (!ctx) throw new Error("useToast must be used inside ToastProvider");
  return ctx;
}
