"use client";

import { AnimatePresence, motion } from "framer-motion";
import { AlertTriangle, CheckCircle2, Info, X } from "lucide-react";
import {
  createContext,
  useCallback,
  useContext,
  useMemo,
  useRef,
  useState,
  type ReactNode,
} from "react";

type ToastTone = "success" | "error" | "info";

interface ToastItem {
  id: number;
  title: string;
  description?: string;
  tone: ToastTone;
}

interface ToastApi {
  toast: (input: { title: string; description?: string; tone?: ToastTone }) => void;
}

const ToastContext = createContext<ToastApi | null>(null);

export function useToast(): ToastApi {
  const context = useContext(ToastContext);
  if (!context) throw new Error("useToast must be used inside <ToastProvider>");
  return context;
}

const TONE_STYLE: Record<ToastTone, { icon: ReactNode; border: string; iconColor: string }> = {
  success: {
    icon: <CheckCircle2 className="size-4" />,
    border: "border-l-sage",
    iconColor: "text-sage",
  },
  error: {
    icon: <AlertTriangle className="size-4" />,
    border: "border-l-rose",
    iconColor: "text-rose",
  },
  info: {
    icon: <Info className="size-4" />,
    border: "border-l-amber",
    iconColor: "text-amber",
  },
};

export function ToastProvider({ children }: { children: ReactNode }) {
  const [items, setItems] = useState<ToastItem[]>([]);
  const counter = useRef(0);

  const dismiss = useCallback((id: number) => {
    setItems((current) => current.filter((item) => item.id !== id));
  }, []);

  const toast = useCallback<ToastApi["toast"]>(
    ({ title, description, tone = "info" }) => {
      const id = ++counter.current;
      setItems((current) => [...current.slice(-2), { id, title, description, tone }]);
      window.setTimeout(() => dismiss(id), 5200);
    },
    [dismiss],
  );

  const value = useMemo(() => ({ toast }), [toast]);

  return (
    <ToastContext.Provider value={value}>
      {children}
      <div className="pointer-events-none fixed bottom-5 right-5 z-[90] flex w-[min(24rem,calc(100vw-2.5rem))] flex-col gap-2.5">
        <AnimatePresence initial={false}>
          {items.map((item) => {
            const style = TONE_STYLE[item.tone];
            return (
              <motion.div
                key={item.id}
                layout
                initial={{ opacity: 0, y: 14, scale: 0.97 }}
                animate={{ opacity: 1, y: 0, scale: 1 }}
                exit={{ opacity: 0, y: 8, scale: 0.97 }}
                transition={{ duration: 0.24, ease: [0.22, 0.8, 0.2, 1] }}
                className={`pointer-events-auto flex items-start gap-3 rounded-xl border border-white/10 border-l-2 ${style.border} bg-[#1a1613]/95 px-4 py-3.5 shadow-[0_24px_60px_-20px_rgba(0,0,0,0.9)] backdrop-blur`}
              >
                <span className={`mt-0.5 ${style.iconColor}`}>{style.icon}</span>
                <div className="min-w-0 flex-1">
                  <p className="text-[0.84rem] font-medium text-cream">{item.title}</p>
                  {item.description ? (
                    <p className="mt-0.5 text-[0.76rem] leading-relaxed text-muted">
                      {item.description}
                    </p>
                  ) : null}
                </div>
                <button
                  onClick={() => dismiss(item.id)}
                  className="rounded-md p-1 text-faint transition hover:bg-white/5 hover:text-cream"
                  aria-label="Dismiss"
                >
                  <X className="size-3.5" />
                </button>
              </motion.div>
            );
          })}
        </AnimatePresence>
      </div>
    </ToastContext.Provider>
  );
}
