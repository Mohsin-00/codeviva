import { useSyncExternalStore } from "react";
import { recall, remember } from "./memory.js";

// Light or dark: what the teacher has chosen, or what the computer is set to. The page that shows
// the demo can set it, too.

const root = document.documentElement;
const system = matchMedia("(prefers-color-scheme: dark)");
const given = root.dataset.theme;

export function applyTheme() {
  root.dataset.theme = recall("theme") ?? given ?? (system.matches ? "dark" : "light");
}

system.addEventListener("change", applyTheme);

function subscribe(tell) {
  const watch = new MutationObserver(tell);
  watch.observe(root, { attributeFilter: ["data-theme"] });
  return () => watch.disconnect();
}

export function useTheme() {
  const theme = useSyncExternalStore(subscribe, () => root.dataset.theme);
  const toggle = () => {
    remember("theme", theme === "dark" ? "light" : "dark");
    applyTheme();
  };
  return [theme, toggle];
}
