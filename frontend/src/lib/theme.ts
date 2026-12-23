"use client";

import { useSyncExternalStore } from "react";

/** Light, dark, or whatever the computer uses. It belongs to this browser, not the account. */
export type Theme = "system" | "light" | "dark";

/**
 * Runs before the page is drawn, so that it never flashes in the other colours. It sets
 * data-theme, which globals.css reads, and again when the choice or the computer changes.
 */
export const THEME_SCRIPT = `(() => {
  const dark = matchMedia("(prefers-color-scheme: dark)");
  const apply = () => {
    let chosen = null;
    try { chosen = localStorage.getItem("theme"); } catch {}
    document.documentElement.dataset.theme =
      chosen === "light" || chosen === "dark" ? chosen : dark.matches ? "dark" : "light";
  };
  apply();
  dark.addEventListener("change", apply);
  addEventListener("storage", apply);
  addEventListener("theme", apply);
})()`;

function read(): Theme {
  try {
    const chosen = localStorage.getItem("theme");
    return chosen === "light" || chosen === "dark" ? chosen : "system";
  } catch {
    return "system";
  }
}

export function setTheme(theme: Theme) {
  try {
    if (theme === "system") localStorage.removeItem("theme");
    else localStorage.setItem("theme", theme);
  } catch {
    // Storage is off: it follows the computer.
  }
  window.dispatchEvent(new Event("theme"));
}

function subscribe(listener: () => void) {
  window.addEventListener("theme", listener);
  window.addEventListener("storage", listener);
  return () => {
    window.removeEventListener("theme", listener);
    window.removeEventListener("storage", listener);
  };
}

export const useTheme = () => useSyncExternalStore(subscribe, read, () => "system" as Theme);
