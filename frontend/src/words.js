// How things are said on the pages.

import { score } from "./insights.js";

export const MARKS = [
  { value: 2, name: "Explained" },
  { value: 1, name: "Partly" },
  { value: 0, name: "Could not" },
];
export const markName = (mark) => MARKS.find(({ value }) => value === mark)?.name ?? "Not asked yet";

export const LEVELS = { 1: "Warm-up", 2: "Core", 3: "Hard" };

export const STYLES = {
  explain: "Explain",
  trace: "Follow the code",
  why: "Why this way",
  "what if": "What if",
  change: "Change it",
  find: "Find it",
  own: "Your own question",
};

const number = new Intl.NumberFormat("en");
export const amount = (n) => number.format(n);
export const count = (n, thing, things = `${thing}s`) => `${number.format(n)} ${n === 1 ? thing : things}`;
export const percent = (share) => `${Math.round(share * 100)}%`;
export const clock = (seconds) => `${Math.floor(seconds / 60)}:${String(Math.floor(seconds % 60)).padStart(2, "0")}`;

export const day = (iso) =>
  new Date(iso)
    .toLocaleDateString("en-GB", { day: "numeric", month: "short", year: "numeric" })
    .replaceAll(" ", "\u00a0"); // a date should not be broken into two lines

/** "a", "a and b", "a, b and c" */
export const listed = (names) =>
  names.length < 2 ? (names[0] ?? "") : `${names.slice(0, -1).join(", ")} and ${names.at(-1)}`;

export const nameOfClass = (course) => course || "Without a class";
export const fileName = (path) => path.split("/").at(-1);

export function languages(report) {
  return listed(report.languages.filter(([, share]) => share >= 0.05).map(([name]) => name));
}

export const cameAtOnce = (report) => report.history.biggest >= 0.8 && report.lines > 150;

/** The result as plain text, to paste into a mail or a mark sheet. */
export function asText(viva) {
  const { points, most, marked } = score(viva.questions);
  const lines = [
    `Viva: ${viva.student}${viva.roll ? `, ${viva.roll}` : ""}`,
    ...(viva.course ? [`Class: ${viva.course}`] : []),
    `Repository: ${viva.report.url || viva.repo}${viva.report.commit ? ` at ${viva.report.commit.slice(0, 7)}` : ""}`,
    `Result: ${points} of ${most} points in ${count(marked, "question")}`,
    "",
  ];
  for (const question of viva.questions) {
    lines.push(`${question.place}. ${question.question.replaceAll("`", "")}`);
    const said = question.ticks.filter((tick) => tick > 0).length;
    const details = [
      question.mark === null ? "Not asked" : markName(question.mark),
      ...(said ? [`${said} of ${question.good_answer.length} points`] : []),
      ...(question.seconds ? [clock(question.seconds)] : []),
    ];
    lines.push(`   ${details.join(", ")}${question.note ? `. ${question.note}` : ""}`);
  }
  return lines.join("\n");
}
