// What the marks say: about one student, and about a class.

/** Points of these questions. Only the ones with a mark count. */
export function score(questions) {
  const marked = questions.filter((question) => question.mark !== null);
  const points = marked.reduce((sum, question) => sum + question.mark, 0);
  const most = marked.length * 2;
  return { marked: marked.length, points, most, share: most ? points / most : null };
}

export const isHeld = (viva) => viva.questions.length > 0 && viva.questions.every((question) => question.mark !== null);
export const isBegun = (viva) => viva.questions.some((question) => question.mark !== null);

/** The same questions, sorted into the areas they are about, in the order of the first one. */
export function byArea(questions) {
  const areas = new Map();
  for (const question of questions) {
    if (!areas.has(question.area)) areas.set(question.area, []);
    areas.get(question.area).push(question);
  }
  return [...areas].map(([area, own]) => ({ area, questions: own, ...score(own) }));
}

/** For a class: every student against every area, and what the class as a whole knows least about. */
export function classResults(vivas) {
  const begun = vivas.filter(isBegun);
  const students = begun
    .map((viva) => ({
      viva,
      ...score(viva.questions),
      areas: Object.fromEntries(byArea(viva.questions).map((entry) => [entry.area, entry])),
    }))
    .sort((a, b) => b.share - a.share || a.viva.student.localeCompare(b.viva.student));
  const all = begun.flatMap((viva) => viva.questions);
  const areas = byArea(all)
    .filter((entry) => entry.marked > 0)
    .sort((a, b) => a.share - b.share);
  return { students, areas, topics: hardest(begun), ...score(all) };
}

/** Kinds of questions that at least two students were asked, those with the fewest points first. */
function hardest(vivas) {
  const topics = new Map();
  for (const viva of vivas) {
    for (const { topic, area, mark } of viva.questions) {
      if (mark === null) continue;
      if (!topics.has(topic)) topics.set(topic, { topic, area, asked: 0, points: 0, failed: 0 });
      const entry = topics.get(topic);
      entry.asked += 1;
      entry.points += mark;
      entry.failed += mark === 0;
    }
  }
  return [...topics.values()]
    .filter((entry) => entry.asked >= 2)
    .map((entry) => ({ ...entry, share: entry.points / (2 * entry.asked) }))
    .sort((a, b) => a.share - b.share || b.asked - a.asked);
}

/** What the ticked points add up to. Only a suggestion: 2 explained, 1 partly, 0 could not. */
export function suggestion(ticks, count, mistakes = 0) {
  if (!count || !ticks.some((tick) => tick > 0)) return null;
  const share = ticks.reduce((sum, tick) => sum + tick, 0) / (2 * count);
  if (share >= 0.7 && !mistakes) return 2;
  return share >= 0.25 ? 1 : 0;
}

/** Dots along a line, moved up where they would lie on top of each other. */
export function stack(values, width, size) {
  const placed = [];
  return values.map((value) => {
    const x = value * width;
    let level = 0;
    while (placed.some((other) => other.level === level && Math.abs(other.x - x) < size)) level += 1;
    placed.push({ x, level });
    return { x, level };
  });
}

/** When the code came in, one line for each person: blocks at a place between 0 and 1, the largest first. */
export function growth({ growth, people }) {
  const begin = Date.parse(growth?.from);
  const length = Date.parse(growth?.to) - begin;
  if (!(length > 0)) return null; // nothing is known, or it was all on one day
  return people
    .map(([name, share]) => ({
      name,
      share,
      blocks: growth.blocks
        .filter(([, who]) => who === name)
        .map(([day, , part]) => ({ day, share: part, at: (Date.parse(day) - begin) / length }))
        .sort((a, b) => b.share - a.share),
    }))
    .filter(({ blocks }) => blocks.length > 0);
}
