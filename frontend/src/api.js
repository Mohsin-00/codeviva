// Everything the pages ask the server. The demo answers the same calls from a recording.

export const isDemo = import.meta.env?.MODE === "demo";

async function ask(path, options = {}) {
  let response;
  try {
    response = await fetch(`/api${path}`, {
      ...options,
      headers: options.body ? { "Content-Type": "application/json" } : undefined,
    });
  } catch {
    throw new Error("The server does not answer. Is it still running?");
  }
  if (response.status === 204) return null;
  const answer = await response.json().catch(() => null);
  if (!response.ok) {
    if (response.status === 401 && path !== "/session" && path !== "/account") dispatchEvent(new Event("logged-out"));
    throw new Error(inWords(answer) ?? `The server had a problem (${response.status}).`);
  }
  return answer;
}

// FastAPI gives one sentence for its own errors, and a list for fields that are not right.
function inWords(answer) {
  if (typeof answer?.detail === "string") return answer.detail;
  const field = answer?.detail?.[0]?.loc?.at(-1);
  return field ? `Please check the field “${field}”.` : undefined;
}

// `keepalive`: what was just written down is still sent when the page is closed.
const send = (method, body) => ({ method, body: body && JSON.stringify(body), keepalive: method === "PATCH" });
const at = (id, question) => `/vivas/${id}/questions/${question}`;

const server = {
  about: () => ask("/about"),
  signUp: (who) => ask("/account", send("POST", who)),
  logIn: (who) => ask("/session", send("POST", who)),
  logOut: () => ask("/session", send("DELETE")),

  vivas: () => ask("/vivas"),
  viva: (id) => ask(`/vivas/${id}`),
  add: (viva) => ask("/vivas", send("POST", viva)),
  addClass: (students) => ask("/classes", send("POST", students)),
  addSampleClass: () => ask("/classes/sample", send("POST")),
  addMember: (id, name) => ask(`/vivas/${id}/members`, send("POST", { name })),
  describe: (id, details) => ask(`/vivas/${id}`, send("PATCH", details)),
  retry: (id) => ask(`/vivas/${id}/retry`, send("POST")),
  remove: (id) => ask(`/vivas/${id}`, send("DELETE")),

  map: (id) => ask(`/vivas/${id}/map`),
  file: (id, path) => ask(`/vivas/${id}/file?${new URLSearchParams({ path })}`),
  alike: (id) => ask(`/vivas/${id}/alike`),
  classAlike: (course) => ask(`/alike?${new URLSearchParams({ course })}`),
  sideBySide: (id, other, { mine, theirs }) =>
    ask(
      `/vivas/${id}/alike/${other}?${new URLSearchParams({
        path: mine.path,
        start: mine.start,
        their_path: theirs.path,
        their_start: theirs.start,
      })}`,
    ),

  spare: (id) => ask(`/vivas/${id}/spare`),
  addQuestion: (id, question) => ask(`/vivas/${id}/questions`, send("POST", question)),
  takeOut: (id, question) => ask(at(id, question), send("DELETE")),
  swap: (id, question) => ask(`${at(id, question)}/swap`, send("POST")),
  reword: (id, question) => ask(`${at(id, question)}/reword`, send("POST")),
  mark: (id, question, changes) => ask(at(id, question), send("PATCH", changes)),
  hear: (id, question, answer) => ask(`${at(id, question)}/hear`, send("POST", { answer })),
};

export const api = isDemo ? (await import("./demo/recording.js")).recording : server;
