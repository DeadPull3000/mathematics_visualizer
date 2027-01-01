"use client";

import { useCallback, useEffect, useRef, useState } from "react";

import { errorMessage } from "@/lib/api";
import { decodeShare, encodeShare, isShareHash, type SharedView } from "@/lib/share";

/**
 * Share links. While `ready`, a share link in the address bar (when the page opens, or pasted later) is decoded
 * and passed to `onOpen`. `share` puts the link for a view into the address bar and the clipboard; `clear` removes
 * a link that no longer describes what is on screen.
 */
export function useSharedLink(ready: boolean, onOpen: (view: SharedView) => void, onError: (error: unknown) => void) {
  const handled = useRef<string | null>(null);
  const [notice, setNotice] = useState("");

  useEffect(() => {
    if (!ready) return;
    const open = () => {
      const hash = window.location.hash;
      if (!isShareHash(hash) || handled.current === hash) return;
      handled.current = hash;
      setNotice("");
      decodeShare(hash).then(onOpen, onError);
    };
    open();
    window.addEventListener("hashchange", open);
    return () => window.removeEventListener("hashchange", open);
  }, [ready, onOpen, onError]);

  const share = useCallback(async (view: SharedView) => {
    let hash: string;
    try {
      hash = await encodeShare(view);
    } catch (error) {
      setNotice(errorMessage(error));
      return;
    }
    handled.current = hash; // it is already on screen
    window.history.replaceState(null, "", hash);
    try {
      await navigator.clipboard.writeText(window.location.href);
      setNotice("Link copied.");
    } catch {
      setNotice("The link is in the address bar.");
    }
  }, []);

  const clear = useCallback(() => {
    handled.current = null;
    setNotice("");
    if (isShareHash(window.location.hash)) {
      window.history.replaceState(null, "", window.location.pathname + window.location.search);
    }
  }, []);

  return { share, clear, notice };
}
