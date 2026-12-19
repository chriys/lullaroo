"use client";

import { useEffect, useState } from "react";

import { syncAccountKeys } from "@/lib/account-keys";
import { EMPTY_KEYS, KEYS_CHANGED_EVENT, loadKeys, type UserKeys } from "@/lib/keys";

/** The saved keys (from the account), kept in sync across components and tabs. */
export function useUserKeys(): { keys: UserKeys; ready: boolean } {
  const [keys, setKeys] = useState<UserKeys>(EMPTY_KEYS);
  const [ready, setReady] = useState(false);
  useEffect(() => {
    let live = true;
    const sync = () => setKeys(loadKeys());
    sync();
    syncAccountKeys().finally(() => {
      if (!live) return;
      sync();
      setReady(true);
    });
    window.addEventListener(KEYS_CHANGED_EVENT, sync);
    window.addEventListener("storage", sync);
    return () => {
      live = false;
      window.removeEventListener(KEYS_CHANGED_EVENT, sync);
      window.removeEventListener("storage", sync);
    };
  }, []);
  return { keys, ready };
}
