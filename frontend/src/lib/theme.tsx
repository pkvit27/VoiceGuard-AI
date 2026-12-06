import React, { createContext, useContext, useEffect, useState } from "react";

type Theme = "dark" | "light";
export type AccentPalette = "violet" | "emerald" | "cyan" | "crimson";

interface ThemeContextValue {
  theme: Theme;
  accent: AccentPalette;
  toggleTheme: () => void;
  setAccent: (accent: AccentPalette) => void;
}

const ThemeContext = createContext<ThemeContextValue | undefined>(undefined);

export function ThemeProvider({ children }: { children: React.ReactNode }) {
  const [theme, setTheme] = useState<Theme>(() => {
    const saved = localStorage.getItem("vg_theme");
    return saved === "light" ? "light" : "dark";
  });

  const [accent, setAccentState] = useState<AccentPalette>(() => {
    const saved = localStorage.getItem("vg_accent");
    if (saved === "emerald" || saved === "cyan" || saved === "crimson") return saved;
    return "violet";
  });

  useEffect(() => {
    const root = document.documentElement;
    if (theme === "dark") {
      root.classList.add("dark");
    } else {
      root.classList.remove("dark");
    }
    localStorage.setItem("vg_theme", theme);
  }, [theme]);

  useEffect(() => {
    document.documentElement.setAttribute("data-accent", accent);
    localStorage.setItem("vg_accent", accent);
  }, [accent]);

  const toggleTheme = () => setTheme((prev) => (prev === "dark" ? "light" : "dark"));
  const setAccent = (next: AccentPalette) => setAccentState(next);

  return (
    <ThemeContext.Provider value={{ theme, accent, toggleTheme, setAccent }}>
      {children}
    </ThemeContext.Provider>
  );
}

export function useTheme(): ThemeContextValue {
  const ctx = useContext(ThemeContext);
  if (!ctx) throw new Error("useTheme must be used inside ThemeProvider");
  return ctx;
}
