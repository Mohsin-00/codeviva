import { useSyncExternalStore } from "react";

// The address says what is open, so a reload stays where it was, and "back" goes back:
//
//   #/                        the class that was open last
//   #/class/Web%207A          the students of a class       …/results   what the class knows
//   #/new  #/new-class        making vivas
//   #/viva/3                  the questions of a viva       …/map  …/same-code  …/result
//   #/viva/3/question/2       the viva itself

const subscribe = (tell) => {
  addEventListener("hashchange", tell);
  return () => removeEventListener("hashchange", tell);
};

export function useRoute() {
  const hash = useSyncExternalStore(subscribe, () => location.hash);
  return read(hash);
}

export function read(hash) {
  const parts = hash.replace(/^#?\/?/, "").split("/").filter(Boolean);
  const [page, name, tab, place] = parts.map(decode);
  if (page === "new" || page === "new-class") return { page };
  if (page === "class") return { page: "class", course: name ?? "", tab: tab ?? "" };
  if (page === "viva" && Number(name)) {
    if (tab === "question" && Number(place)) return { page: "live", viva: Number(name), place: Number(place) };
    return { page: "viva", viva: Number(name), tab: tab ?? "" };
  }
  return { page: "class", course: null, tab: "" };
}

function decode(part) {
  try {
    return decodeURIComponent(part);
  } catch {
    return part;
  }
}

const NO_CLASS = "-"; // an empty part would be lost in the address

export const toClass = (course, tab = "") =>
  `#/class/${encodeURIComponent(course || NO_CLASS)}${tab ? `/${tab}` : ""}`;
export const courseOf = (name) => (name === NO_CLASS ? "" : name);
export const toViva = (id, tab = "") => `#/viva/${id}${tab ? `/${tab}` : ""}`;
export const toQuestion = (id, place) => `#/viva/${id}/question/${place}`;
export const go = (hash) => {
  location.hash = hash;
};
