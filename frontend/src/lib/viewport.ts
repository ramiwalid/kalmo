"use client";

import { useEffect } from "react";

/**
 * On iPhones the keyboard covers the page without resizing it, so anything pinned to the bottom
 * (a sheet, a search list) ends up behind it. This tracks the part of the screen that's actually
 * visible and exposes it as CSS variables for globals.css:
 *   --vvh        visible height
 *   --kb         how far the keyboard reaches up from the bottom of the layout
 *   --sheet-pad  bottom padding for sheets: the home-indicator inset, or less with a keyboard up
 *   --nav-space  room the tab bar takes, or none while the keyboard hides it
 */
export function useViewportVars() {
  useEffect(() => {
    const vv = window.visualViewport;
    if (!vv) return;
    const root = document.documentElement.style;
    let frame = 0;
    // Android resizes the whole page for the keyboard instead (see interactiveWidget in layout.tsx),
    // so there it shows up as the page getting shorter than it has been at this width.
    const tallest = new Map<number, number>();
    const update = () => {
      cancelAnimationFrame(frame);
      frame = requestAnimationFrame(() => {
        // Pinch-zoom also shrinks the visual viewport; that's not a keyboard.
        const zoomed = vv.scale > 1.01;
        const kb = zoomed ? 0 : Math.max(0, Math.round(window.innerHeight - vv.height - vv.offsetTop));
        const width = window.innerWidth;
        const full = Math.max(tallest.get(width) ?? 0, vv.height);
        tallest.set(width, full);
        const open = !zoomed && (kb > 80 || full - vv.height > 150);
        root.setProperty("--vvh", zoomed ? "100dvh" : `${Math.round(vv.height)}px`);
        root.setProperty("--kb", `${kb}px`);
        root.setProperty("--sheet-pad", open ? "0.75rem" : "calc(1rem + var(--safe-bottom))");
        root.setProperty("--nav-space", open ? "0px" : "calc(var(--nav-height) + var(--safe-bottom))");
      });
    };
    update();
    vv.addEventListener("resize", update);
    vv.addEventListener("scroll", update);
    return () => {
      cancelAnimationFrame(frame);
      vv.removeEventListener("resize", update);
      vv.removeEventListener("scroll", update);
    };
  }, []);
}
