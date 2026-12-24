// Reading a class from whatever was pasted: rows out of Excel or Google Sheets, a CSV file, or lines
// that were typed. The columns may be in any order.

const LINK = /(?:https?:\/\/)?(?:www\.)?github\.com[/:][^\s,;"']+/i;
const EMAIL = /\S+@\S+\.\S+/;
const HEADING = /\b(name|student|roll|reg|link|repo|github|url|email)\b/i;

/** [{ student, roll, link, problem }], one for each row. */
export function readClass(text) {
  const rows = text.split(/\r?\n/).filter((row) => row.trim());
  return rows
    .filter((row, index) => !(index === 0 && !LINK.test(row) && HEADING.test(row)))
    .map(readRow);
}

function readRow(row) {
  const link = row.match(LINK)?.[0] ?? "";
  const cells = divide(row)
    .map((cell) => cell.replace(LINK, "").trim())
    .filter((cell) => cell && !EMAIL.test(cell));
  let roll = cells.find(isRoll) ?? "";
  let student = cells.find((cell) => cell !== roll && /\p{L}/u.test(cell) && !/^https?:/i.test(cell)) ?? "";
  if (!roll) {
    // "Ayesha Khan 70123" was typed with spaces only.
    const parts = student.match(/^(.*\p{L})\s+([\w/-]*\d[\w/-]*)$/u);
    if (parts) [, student, roll] = parts;
  }
  // Without a name, the account on GitHub is better than nothing.
  if (!student && link) student = link.split(/github\.com[/:]/i)[1].split("/")[0];
  return { student, roll, link, problem: link ? "" : "There is no link to GitHub in this row" };
}

function divide(row) {
  if (row.includes("\t")) return row.split("\t");
  const sign = row.includes(";") ? ";" : ",";
  // A cell in quotes may have a comma in it: "Khan, Ayesha",70123
  const cells = row.match(new RegExp(`"[^"]*"|[^${sign}]+`, "g")) ?? [];
  return cells.map((cell) => cell.replace(/^\s*"|"\s*$/g, ""));
}

/** "70123456", "BSSE-F23-017" and "S/12", but not "Ayesha 2". */
const isRoll = (cell) => /\d/.test(cell) && !/\s/.test(cell) && !/^\d{1,3}\.?$/.test(cell);
