"use client";

import { useSyncExternalStore } from "react";
import { store } from "./browser-storage";

/** A list kept in this browser, the same in every tab. `parse` reads what was stored. */
export function browserList<T>(key: string, parse: (stored: string | null) => T[]) {
  const none: T[] = [];
  let current: T[] | null = null; // null until first read
  const listeners = new Set<() => void>();

  function get(): T[] {
    if (current) return current;
    try {
      current = parse(localStorage.getItem(key));
    } catch {
      current = none;
    }
    return current;
  }

  function changed() {
    listeners.forEach((listener) => listener());
  }

  function set(list: T[]) {
    current = list;
    store(key, list.length > 0 ? list : null);
    changed();
  }

  function onOtherTab(event: StorageEvent) {
    if (event.key !== key && event.key !== null) return;
    current = null;
    changed();
  }

  function subscribe(listener: () => void) {
    if (listeners.size === 0) window.addEventListener("storage", onOtherTab);
    listeners.add(listener);
    return () => {
      listeners.delete(listener);
      if (listeners.size === 0) window.removeEventListener("storage", onOtherTab);
    };
  }

  const useList = () => useSyncExternalStore(subscribe, get, () => none);
  return { get, set, useList };
}
