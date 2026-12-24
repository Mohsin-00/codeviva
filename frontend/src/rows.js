// Lines of code as the server sends them: { n: 12, t: [["def", "k"], [" save", "f"]] }. A line without
// a number stands for a gap.

const GAP = { n: 0, t: [] };

/** Some runs of lines out of a file, with a gap between them. */
export function cut(rows, runs) {
  return runs.flatMap(([first, last], index) => [...(index ? [GAP] : []), ...rows.slice(first - 1, last)]);
}

const LINES_AROUND = 3;
const FEWEST_LINES = 10;

/** Only the lines next to those that the question is about, so that a phone has room for the answer too. */
export function near(rows, focus) {
  let kept = rows.filter(({ n }) => n && focus.some((line) => Math.abs(line - n) <= LINES_AROUND));
  if (kept.length < FEWEST_LINES) {
    const start = Math.max(0, Math.min(rows.indexOf(kept[0]), rows.length - FEWEST_LINES));
    kept = rows.slice(start, start + FEWEST_LINES).filter(({ n }) => n);
  }
  return kept.flatMap((row, index) => (index && row.n > kept[index - 1].n + 1 ? [GAP, row] : [row]));
}

/** Without comments, and without the lines that had nothing else on them. */
export function withoutComments(rows) {
  return rows
    .map((row) => ({ ...row, t: row.t.filter(([, kind]) => kind !== "c") }))
    .filter((row, index) => row.n === 0 || !onlyHadComments(rows[index], row));
}

function onlyHadComments(before, after) {
  return before.t.some(([, kind]) => kind === "c") && !after.t.some(([text]) => text.trim());
}
