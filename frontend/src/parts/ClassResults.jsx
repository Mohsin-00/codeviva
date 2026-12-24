import { api } from "../api.js";
import { useAnswer, useWidth } from "../hooks.js";
import { classResults, stack } from "../insights.js";
import { toViva } from "../route.js";
import { count, percent } from "../words.js";
import { Mark } from "./Marks.jsx";

/** What the marks say about the class as a whole: who, in which areas, and what to teach again. */
export default function ClassResults({ vivas, course }) {
  const results = classResults(vivas);
  if (results.students.length === 0) {
    return <p className="empty">Nothing to show yet. As soon as you mark the first answers, this page fills up.</p>;
  }
  return (
    <div className="results">
      <div className="results-left">
        <section>
          <h2>How everybody did</h2>
          <Strip students={results.students} average={results.share} />
        </section>
        <SameCode vivas={vivas} course={course} />
      </div>
      <Again results={results} />
      <Grid results={results} />
    </div>
  );
}

const DOT = 26;

function Strip({ students, average }) {
  const [ref, width] = useWidth();
  const room = Math.max(0, width - DOT);
  const dots = stack(students.map((entry) => entry.share), room, DOT + 3);
  const height = (Math.max(...dots.map((dot) => dot.level)) + 1) * (DOT + 3);
  return (
    <div className="strip" ref={ref}>
      <div className="strip-dots" style={{ height }}>
        {students.map(({ viva, share }, index) => (
          <a
            key={viva.id}
            className="strip-dot"
            href={toViva(viva.id, "result")}
            style={{ left: dots[index].x, bottom: dots[index].level * (DOT + 3) }}
            aria-label={`${viva.student}, ${percent(share)}`}
          >
            {initials(viva.student)}
            <span className="tip">
              {viva.student} <b>{percent(share)}</b>
            </span>
          </a>
        ))}
        <span className="average" style={{ left: average * room + DOT / 2 }}>
          <span>Average {percent(average)}</span>
        </span>
      </div>
      <div className="strip-axis" aria-hidden="true">
        {[0, 0.25, 0.5, 0.75, 1].map((share) => (
          <span key={share} style={{ left: share * room + DOT / 2 }}>
            {percent(share)}
          </span>
        ))}
      </div>
    </div>
  );
}

const initials = (name) =>
  name
    .split(/\s+/)
    .slice(0, 2)
    .map((word) => word[0])
    .join("");

function Again({ results }) {
  const weak = results.topics.filter((entry) => entry.share < 0.6).slice(0, 4);
  if (weak.length === 0) return null;
  return (
    <section>
      <h2>Worth going over again</h2>
      <p className="section-about">Questions that several students got, and that few could answer.</p>
      <ol className="again">
        {weak.map(({ topic, area, asked, failed, share }) => (
          <li key={topic}>
            <span className="again-share">{percent(share)}</span>
            <span>
              <strong>{topic}</strong>
              <small>
                {area}. {failed === 0 ? `Asked ${asked} times, never fully explained.` : `${failed} of ${asked} could not explain it.`}
              </small>
            </span>
          </li>
        ))}
      </ol>
    </section>
  );
}

function Grid({ results }) {
  return (
    <section className="wide">
      <h2>Student by student</h2>
      <p className="section-about">The share of the points in each area. The class knows least about what is on the left.</p>
      <div className="scroll">
        <table className="grid">
          <thead>
            <tr>
              <th>Student</th>
              {results.areas.map(({ area }) => (
                <th key={area}>{area}</th>
              ))}
              <th>All</th>
            </tr>
          </thead>
          <tbody>
            {results.students.map(({ viva, areas, share }) => (
              <tr key={viva.id}>
                <th scope="row">
                  <a href={toViva(viva.id, "result")}>{viva.student}</a>
                </th>
                {results.areas.map(({ area }) => (
                  <Cell key={area} entry={areas[area]} />
                ))}
                <td className="grid-all">{percent(share)}</td>
              </tr>
            ))}
          </tbody>
          <tfoot>
            <tr>
              <th scope="row">Class</th>
              {results.areas.map(({ area, share }) => (
                <td key={area}>{percent(share)}</td>
              ))}
              <td className="grid-all">{percent(results.share)}</td>
            </tr>
          </tfoot>
        </table>
      </div>
      <p className="legend">
        <Mark mark={2} label={false} /> Explained <Mark mark={1} label={false} /> Partly <Mark mark={0} label={false} /> Could not
      </p>
    </section>
  );
}

function Cell({ entry }) {
  if (!entry || entry.share === null) return <td className="cell none" aria-label="Not asked" />;
  const step = Math.round(entry.share * 4); // from 0 to 4, the colours of the scale
  return (
    <td className={`cell step-${step}`} title={`${percent(entry.share)} in ${count(entry.marked, "question")}`}>
      <span className="cell-marks">
        {entry.questions.filter((question) => question.mark !== null).map((question, index) => (
          <Mark key={index} mark={question.mark} size={13} />
        ))}
      </span>
    </td>
  );
}

function SameCode({ vivas, course }) {
  const ready = vivas.filter((viva) => viva.status === "ready").length;
  const { answer: alike } = useAnswer(() => api.classAlike(course), [course, ready]);
  const names = Object.fromEntries(vivas.map((viva) => [viva.id, viva.student]));
  const pairs = Object.entries(alike ?? {}).flatMap(([id, others]) =>
    others.filter((other) => other.viva > Number(id)).map((other) => ({ id: Number(id), ...other })),
  );
  if (pairs.length === 0) return null;
  return (
    <section>
      <h2>The same code</h2>
      <p className="section-about">Functions that do the same steps in the same order, whatever the names are.</p>
      <ul className="pairs">
        {pairs
          .sort((a, b) => b.functions - a.functions)
          .map((pair) => (
            <li key={`${pair.id}-${pair.viva}`}>
              <a href={toViva(pair.id, "same-code")}>
                {names[pair.id]} and {pair.student}
              </a>
              , {count(pair.functions, "function")}
            </li>
          ))}
      </ul>
    </section>
  );
}
