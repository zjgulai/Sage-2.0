"use client";

import * as React from "react";

export type SageLang = "zh" | "en";

interface LangContextValue {
  lang: SageLang;
  setLang: (next: SageLang) => void;
  toggleLang: () => void;
}

const LangContext = React.createContext<LangContextValue | null>(null);

export function LangProvider({
  children,
  initialLang = "zh",
}: {
  children: React.ReactNode;
  initialLang?: SageLang;
}) {
  const [lang] = React.useState<SageLang>(initialLang);

  React.useEffect(() => {
    if (initialLang !== "zh") return;
    try {
      const param = new URLSearchParams(window.location.search).get("lang");
      if (param === "en") {
        window.location.replace("/index-en.html");
      }
    } catch {
      // ignore URL parsing errors
    }
  }, [initialLang]);

  const setLang = React.useCallback(
    (next: SageLang) => {
      if (next === lang || typeof window === "undefined") return;
      window.location.assign(next === "en" ? "/index-en.html" : "/");
    },
    [lang],
  );

  const toggleLang = React.useCallback(() => {
    if (typeof window === "undefined") return;
    window.location.assign(lang === "zh" ? "/index-en.html" : "/");
  }, [lang]);

  const value = React.useMemo<LangContextValue>(
    () => ({ lang, setLang, toggleLang }),
    [lang, setLang, toggleLang],
  );

  return <LangContext.Provider value={value}>{children}</LangContext.Provider>;
}

export function useLang(): LangContextValue {
  const ctx = React.useContext(LangContext);
  if (!ctx) {
    throw new Error("useLang must be used within a LangProvider");
  }
  return ctx;
}
