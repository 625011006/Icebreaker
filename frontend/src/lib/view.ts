"use client";

import { useEffect, useSyncExternalStore } from "react";
import { store } from "./browser-storage";

const PLACE = "place-before-sign-in";

/** Signing in goes through Google, which loses the part of the address behind the "#". */
export function rememberPlace() {
  try {
    sessionStorage.setItem(PLACE, window.location.hash);
  } catch {
    // Storage is off: they start on the home page.
  }
}

function returnToPlace() {
  try {
    const place = sessionStorage.getItem(PLACE);
    sessionStorage.removeItem(PLACE);
    if (place && !window.location.hash) window.location.replace(place);
  } catch {
    // Storage is off.
  }
}

function subscribe(listener: () => void) {
  window.addEventListener("hashchange", listener);
  returnToPlace();
  return () => window.removeEventListener("hashchange", listener);
}

/** The part of the address behind the "#". Null on the server, which can't see it. */
export const useHash = () =>
  useSyncExternalStore(subscribe, () => window.location.hash, () => null);

const WELCOMED = "welcomed"; // the student who answered or skipped the welcome step
const never = () => () => {};

/**
 * Whether this browser knows that the student is past the welcome step. The account knows
 * too, but only once it has loaded, and until then the home page would have to wait.
 */
export function useWelcomed(studentId: string, done: boolean): boolean {
  useEffect(() => {
    if (done && studentId) store(WELCOMED, studentId);
  }, [done, studentId]);
  return useSyncExternalStore(
    never,
    () => {
      try {
        return localStorage.getItem(WELCOMED) === JSON.stringify(studentId);
      } catch {
        return false;
      }
    },
    () => false,
  );
}
