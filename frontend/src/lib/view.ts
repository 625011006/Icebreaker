"use client";

import { useSyncExternalStore } from "react";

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
