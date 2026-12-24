import { useState } from "react";
import { api } from "../api.js";
import { useAnswer } from "../hooks.js";
import { toViva } from "../route.js";
import { count, percent } from "../words.js";
import { Spare } from "./Bank.jsx";

/** Functions that another student of the class has as well, next to each other. */
export default function SameCode({ viva, alike, change }) {
  const [open, setOpen] = useState({ other: 0, pair: 0 });
  const other = alike[Math.min(open.other, alike.length - 1)];
  const pair = other.pairs[Math.min(open.pair, other.pairs.length - 1)];
  return (
    <div className="same-code">
      <p className="lead">
        These functions do the same steps in the same order, even where the names are different. That is no proof of
        anything: both students may have followed the same tutorial. Ask both of them about it.
      </p>
      <nav className="same-list" aria-label="Functions that are the same">
        {alike.map((entry, index) => (
          <section key={entry.viva}>
            <h2>
              <a href={toViva(entry.viva)}>{entry.student}</a>
            </h2>
            <p>
              {count(entry.pairs.length, "function")}, {percent(entry.share)} of {viva.student}’s code
            </p>
            <ul>
              {entry.pairs.map((candidate, which) => (
                <li key={which}>
                  <button
                    type="button"
                    aria-pressed={candidate === pair}
                    onClick={() => setOpen({ other: index, pair: which })}
                  >
                    <code>{candidate.mine.name}</code> and <code>{candidate.theirs.name}</code>
                  </button>
                </li>
              ))}
            </ul>
          </section>
        ))}
      </nav>
      <SideBySide key={`${other.viva}:${pair.mine.path}:${pair.mine.start}`} viva={viva} other={other} pair={pair} />
      <AskAbout viva={viva} place={pair.mine} change={change} />
    </div>
  );
}

function SideBySide({ viva, other, pair }) {
  const { answer, error } = useAnswer(() => api.sideBySide(viva.id, other.viva, pair), []);
  if (error) return <p className="error">{error}</p>;
  if (!answer) return <p className="loading">Laying them side by side…</p>;
  return (
    <section className="twins">
      <p className="twins-about">
        <b>{percent(answer.same)}</b> the same.{" "}
        {answer.renamed.length > 0 ? "The names are different:" : "The names are the same, too."}
      </p>
      {answer.renamed.length > 0 && (
        <ul className="renamed">
          {answer.renamed.slice(0, 8).map(([mine, theirs]) => (
            <li key={mine}>
              <code>{mine}</code>
              <span aria-label="is">=</span>
              <code>{theirs}</code>
            </li>
          ))}
        </ul>
      )}
      <div className="twins-code">
        <Half name={viva.student} place={pair.mine} rows={answer.my_rows} same={answer.my_lines} />
        <Half name={other.student} place={pair.theirs} rows={answer.their_rows} same={answer.their_lines} />
      </div>
    </section>
  );
}

function Half({ name, place, rows, same }) {
  const marked = new Set(same);
  return (
    <figure className="listing">
      <figcaption>
        <b>{name}</b>
        <span className="path">{place.path}</span>
      </figcaption>
      <ol className="rows" tabIndex={0} aria-label={`Code of ${name}`} style={{ "--digits": String(place.end).length }}>
        {rows.map(({ n, t }) => (
          <li key={n} className={marked.has(n) ? "same" : undefined}>
            <span className="number">{n}</span>
            <span className="line">
              {t.map(([text, kind], piece) => (
                <span key={piece} className={kind || undefined}>
                  {text}
                </span>
              ))}
            </span>
          </li>
        ))}
      </ol>
    </figure>
  );
}

/** The questions there are about this function: who has written it can answer them. */
function AskAbout({ viva, place, change }) {
  const { answer: spare } = useAnswer(() => api.spare(viva.id), [viva.id]);
  const isHere = (question) => question.code?.path === place.path && question.code?.start === place.start;
  const asked = viva.questions.filter(isHere);
  const ids = new Set(asked.map((question) => question.id));
  const others = (spare ?? []).filter((question) => isHere(question) && !ids.has(question.id));
  if (asked.length + others.length === 0) return null;
  return (
    <section className="ask-about">
      <h2>Ask {viva.student} about it</h2>
      {asked.length > 0 && (
        <p>
          {count(asked.length, "question")} about <code>{place.name}</code> {asked.length === 1 ? "is" : "are"} already in the viva.
        </p>
      )}
      <ul className="bank">
        {others.slice(0, 5).map((question) => (
          <Spare key={question.id} question={question} viva={viva} change={change} />
        ))}
      </ul>
    </section>
  );
}
