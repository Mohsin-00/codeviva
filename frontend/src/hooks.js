import { createContext, useCallback, useContext, useEffect, useRef, useState, useSyncExternalStore } from "react";
import { api } from "./api.js";

const EVERY_MS = 1000;

/** What the server says about itself: whether there is a language model, and who is logged in. */
export const About = createContext({ model: "", accounts: false, teacher: null });
export const useAbout = () => useContext(About);

const phone = matchMedia("(max-width: 760px)");
const onTurn = (tell) => {
  phone.addEventListener("change", tell);
  return () => phone.removeEventListener("change", tell);
};
export const useIsPhone = () => useSyncExternalStore(onTurn, () => phone.matches);

/** One viva. As long as it is being prepared, it is asked for again and again. */
export function useViva(id) {
  const [state, setState] = useState({ viva: null, error: "" });

  useEffect(() => {
    let timer;
    let gone = false;
    async function load() {
      try {
        const viva = await api.viva(id);
        if (gone) return;
        setState({ viva, error: "" });
        if (viva.status === "working") timer = setTimeout(load, EVERY_MS);
      } catch (problem) {
        if (!gone) setState((old) => ({ ...old, error: problem.message }));
      }
    }
    load();
    return () => {
      gone = true;
      clearTimeout(timer);
    };
    // A viva that is tried again is "working" once more, and has to be watched again.
  }, [id, state.viva?.status === "failed"]);

  /** Do something to the viva. The server answers with the viva as it is afterwards. */
  const change = useCallback(async (doing) => {
    try {
      const viva = await doing;
      if (viva?.questions) setState({ viva, error: "" });
      return viva;
    } catch (problem) {
      setState((old) => ({ ...old, error: problem.message }));
      return null;
    }
  }, []);

  return { ...state, change };
}

/** All vivas, for the class page. */
export function useVivas() {
  const [state, setState] = useState({ vivas: null, error: "" });

  const load = useCallback(async () => {
    try {
      setState({ vivas: await api.vivas(), error: "" });
    } catch (problem) {
      setState((old) => ({ ...old, error: problem.message }));
    }
  }, []);

  const busy = state.vivas?.some((viva) => viva.status === "working");
  useEffect(() => {
    load();
    if (!busy) return;
    const timer = setInterval(load, EVERY_MS);
    return () => clearInterval(timer);
  }, [load, busy]);

  return { ...state, reload: load };
}

/** Something that is asked for once, and again when one of `needs` changes. */
export function useAnswer(ask, needs) {
  const [state, setState] = useState({ answer: null, error: "" });
  useEffect(() => {
    let gone = false;
    setState({ answer: null, error: "" });
    Promise.resolve(ask()).then(
      (answer) => gone || setState({ answer, error: "" }),
      (problem) => gone || setState({ answer: null, error: problem.message }),
    );
    return () => {
      gone = true;
    };
  }, needs);
  return state;
}

/** The size of an element, for drawings that have to fill it. */
export function useWidth() {
  const ref = useRef(null);
  const [width, setWidth] = useState(0);
  useEffect(() => {
    const watcher = new ResizeObserver(([entry]) => setWidth(Math.floor(entry.contentRect.width)));
    watcher.observe(ref.current);
    return () => watcher.disconnect();
  }, []);
  return [ref, width];
}

/** Keys that do something, as long as nobody is typing. */
export function useKeys(keys, isOn = true) {
  const latest = useRef(keys);
  latest.current = keys;
  useEffect(() => {
    if (!isOn) return;
    function press(event) {
      const isTyping = event.target.matches("input:not([type=checkbox], [type=radio]), textarea, select");
      if (event.ctrlKey || event.metaKey || event.altKey) return;
      if (isTyping && event.key !== "Escape") return;
      const act = latest.current[event.key];
      if (!act) return;
      event.preventDefault();
      act();
    }
    addEventListener("keydown", press);
    return () => removeEventListener("keydown", press);
  }, [isOn]);
}
