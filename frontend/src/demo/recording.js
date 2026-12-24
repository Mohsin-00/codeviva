// The demo: vivas that were recorded from the real server (see `codeviva/record.py`). Marks, notes
// and changes work, but are only kept until the page is closed.

import { cut } from "../rows.js";
import recorded from "./recorded.json";

const vivas = new Map(structuredClone(recorded).map((entry) => [entry.viva.id, prepare(entry)]));
const wait = (ms) => new Promise((done) => setTimeout(done, ms));

/** An answer that was checked, but has no mark yet, is played back when somebody presses the button. */
function prepare(entry) {
  for (const question of entry.viva.questions) {
    if (question.heard && question.mark === null) {
      question.playback = { answer: question.answer, heard: question.heard, ticks: question.ticks };
      Object.assign(question, { heard: null, ticks: [], can_be_heard: true });
    }
  }
  return entry;
}

function find(id) {
  const entry = vivas.get(id);
  if (!entry) throw new Error("This viva does not exist. It may have been deleted.");
  return entry;
}

const withRows = (entry, question) => {
  const rows = question.code && entry.files[question.code.path];
  return rows ? { ...question, code: { ...question.code, rows: cut(rows, question.code.runs) } } : question;
};

/** Each answer is a copy, as it would be from a server. */
const answer = (entry) =>
  structuredClone({
    ...entry.viva,
    questions: entry.viva.questions.map((question) => withRows(entry, question)),
    spare: entry.spare.filter((question) => !question.dropped).length,
  });

const EMPTY = { mark: null, note: "", ticks: [], answer: "", heard: null, seconds: 0 };

/** From easy to hard, but never before a question that was answered already. */
function putIn({ viva }, question) {
  const later = viva.questions.findIndex((other) => other.mark === null && other.level > question.level);
  const marked = viva.questions.findLastIndex((other) => other.mark !== null) + 1;
  viva.questions.splice(Math.max(later < 0 ? viva.questions.length : later, marked), 0, { ...question, ...EMPTY });
  number(viva);
}

const number = (viva) => viva.questions.forEach((question, index) => (question.place = index + 1));

const nextId = () => 1 + Math.max(...[...vivas.values()].flatMap(({ viva, spare }) => [...viva.questions, ...spare].map(({ id }) => id)));

/** Those who are still in the same class. A viva can be moved or deleted here, too. */
const inTheSameClass = (entry) =>
  entry.alike.filter((other) => vivas.has(other.viva) && find(other.viva).viva.course === entry.viva.course);

const onlyRecorded = async () => {
  await wait(300);
  throw new Error("This is a recording and cannot read a new repository. The vivas here show what you would get.");
};

export const recording = {
  about: async () => ({ model: "", accounts: false, teacher: null }),
  vivas: async () =>
    [...vivas.values()].map(({ listed, viva }) => ({
      ...structuredClone(listed),
      student: viva.student,
      roll: viva.roll,
      course: viva.course,
      questions: viva.questions.map(({ kind, mark, seconds, area, topic }) => ({ kind, mark, seconds, area, topic })),
    })),
  viva: async (id) => answer(find(id)),
  add: onlyRecorded,
  addClass: onlyRecorded,
  describe: async (id, details) => {
    Object.assign(find(id).viva, details);
    return answer(find(id));
  },
  retry: async (id) => answer(find(id)),
  remove: async (id) => {
    vivas.delete(id);
    return null;
  },

  map: async (id) => find(id).map,
  file: async (id, path) => {
    const rows = find(id).files[path];
    if (!rows) throw new Error("This file is not in the recording. It only has the files with questions about them.");
    return { path, rows };
  },
  alike: async (id) => inTheSameClass(find(id)).map((other) => ({ ...other, student: find(other.viva).viva.student })),
  classAlike: async (course) =>
    Object.fromEntries(
      [...vivas.values()]
        .filter(({ viva }) => viva.course === course)
        .map((entry) => [
          entry.viva.id,
          inTheSameClass(entry).map((other) => ({
            viva: other.viva,
            student: find(other.viva).viva.student,
            functions: other.pairs.length,
          })),
        ])
        .filter(([, others]) => others.length > 0),
    ),
  sideBySide: async (id, other, pair) => pair.side_by_side,

  spare: async (id) => structuredClone(find(id).spare),
  addQuestion: async (id, { spare, question, good_answer }) => {
    const entry = find(id);
    if (spare !== undefined) {
      const [taken] = entry.spare.splice(entry.spare.findIndex((other) => other.id === spare), 1);
      putIn(entry, taken);
    } else {
      const about = { kind: "own", area: "Other", topic: "Own question", style: "own", level: 2, code: null };
      putIn(entry, { id: nextId(), question, good_answer, follow_up: "", weak_answer: "", ...about });
    }
    return answer(entry);
  },
  takeOut: async (id, question) => {
    const entry = find(id);
    const [out] = entry.viva.questions.splice(entry.viva.questions.findIndex((other) => other.id === question), 1);
    entry.spare.push({ ...out, ...EMPTY, dropped: true });
    number(entry.viva);
    return answer(entry);
  },
  swap: async (id, question) => {
    const { viva, spare } = find(id);
    const index = viva.questions.findIndex((other) => other.id === question);
    const [next] = spare.splice(spare.findIndex((other) => !other.dropped), 1);
    const [out] = viva.questions.splice(index, 1, { ...next, ...EMPTY });
    spare.push({ ...out, ...EMPTY, dropped: true });
    number(viva);
    return answer(find(id));
  },
  mark: async (id, question, changes) => {
    const entry = find(id);
    Object.assign(entry.viva.questions.find((other) => other.id === question), changes);
    return answer(entry);
  },
  hear: async (id, question, said) => {
    const entry = find(id);
    const asked = entry.viva.questions.find((other) => other.id === question);
    await wait(1100);
    if (said !== asked.playback.answer) {
      throw new Error("This is a recording. It only knows the answer that was here when the page was opened.");
    }
    Object.assign(asked, { answer: said, heard: asked.playback.heard, ticks: [...asked.playback.ticks] });
    return answer(entry);
  },
};
