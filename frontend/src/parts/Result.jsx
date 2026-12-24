import { useEffect, useState } from "react";
import { isDemo } from "../api.js";
import { useVivas, useWidth } from "../hooks.js";
import { byArea, isBegun, score, stack } from "../insights.js";
import { toQuestion } from "../route.js";
import { asText, clock, count, day, markName, percent } from "../words.js";
import { Copy, Print } from "./Icons.jsx";
import { Mark } from "./Marks.jsx";
import Rich from "./Rich.jsx";

/** How it went: the points, what they are made of, and a sheet to print and sign. */
export default function Result({ viva }) {
  const { points, most, marked, share } = score(viva.questions);
  const seconds = viva.questions.reduce((sum, question) => sum + question.seconds, 0);
  return (
    <div className="result">
      <header className="print-only">
        <h1>{viva.student}</h1>
        <p>
          {viva.roll && `${viva.roll}, `}
          {viva.course && `${viva.course}, `}
          {viva.report.url || viva.repo}, {day(viva.created_at)}
        </p>
      </header>
      <section className="result-head">
        <p className="big">
          {percent(share)}
          <span>
            {points} of {most} points in {count(marked, "question")}
            {seconds > 0 && `, ${Math.max(1, Math.round(seconds / 60))} minutes`}
          </span>
        </p>
        <Among viva={viva} share={share} />
        <div className="actions">
          <CopyResult viva={viva} />
          {!isDemo && (
            <button type="button" onClick={() => print()}>
              <Print />
              Print or save as PDF
            </button>
          )}
        </div>
      </section>
      <Areas viva={viva} />
      <Sheet viva={viva} />
      <p className="signature">
        <span>Examiner</span>
        <span>Date</span>
      </p>
    </div>
  );
}

/** Where this student is among the others of the class. */
function Among({ viva, share }) {
  const { vivas } = useVivas();
  const [ref, width] = useWidth();
  const others = (vivas ?? []).filter((other) => other.course === viva.course && other.id !== viva.id && isBegun(other));
  const room = Math.max(0, width - 16);
  const shares = [share, ...others.map((other) => score(other.questions).share)];
  const dots = stack(shares, room, 15);
  const height = (Math.max(...dots.map((dot) => dot.level)) + 1) * 15 + 4;
  return (
    <div className="among" ref={ref}>
      {others.length > 1 && (
        <>
          <div className="among-dots" style={{ height }}>
            {dots.map((dot, index) => (
              <i key={index} className={index === 0 ? "me" : ""} style={{ left: dot.x, bottom: dot.level * 15 }} />
            ))}
          </div>
          <p className="among-text">
            <span>0%</span>
            <span>
              {viva.student} and {count(others.length, "other")} in the class
            </span>
            <span>100%</span>
          </p>
        </>
      )}
    </div>
  );
}

function Areas({ viva }) {
  const areas = byArea(viva.questions).filter((entry) => entry.marked > 0).sort((a, b) => a.share - b.share);
  return (
    <section>
      <h2>By area</h2>
      <ul className="area-results">
        {areas.map(({ area, questions, share }) => (
          <li key={area}>
            <span>{area}</span>
            <span className="bar">
              <i style={{ width: `${share * 100}%` }} />
            </span>
            <span className="bar-end">{percent(share)}</span>
            <span className="marks">
              {questions.filter((question) => question.mark !== null).map((question) => (
                <Mark key={question.id} mark={question.mark} size={14} />
              ))}
            </span>
          </li>
        ))}
      </ul>
    </section>
  );
}

function Sheet({ viva }) {
  return (
    <section className="sheet">
      <h2>Question by question</h2>
      <ol>
        {viva.questions.map((question) => {
          const said = question.ticks.filter((tick) => tick > 0).length;
          return (
            <li key={question.id}>
              <Mark mark={question.mark} size={20} />
              <div>
                <p className="question-text">
                  <a href={toQuestion(viva.id, question.place)}>{question.place}.</a> <Rich>{question.question}</Rich>
                </p>
                <p className="question-about">
                  <span>{markName(question.mark)}</span>
                  {said > 0 && (
                    <span>
                      {said} of {question.good_answer.length} points
                    </span>
                  )}
                  {question.seconds > 0 && <span>{clock(question.seconds)}</span>}
                  <span>{question.area}</span>
                </p>
                {question.note && <p className="question-note">{question.note}</p>}
                {question.answer && <blockquote>{question.answer}</blockquote>}
              </div>
            </li>
          );
        })}
      </ol>
    </section>
  );
}

async function copyText(text) {
  try {
    await navigator.clipboard.writeText(text);
    return true;
  } catch {
    // Without HTTPS there is no clipboard. The old way still works then.
    const field = document.createElement("textarea");
    field.value = text;
    document.body.append(field);
    field.select();
    const isDone = document.execCommand("copy");
    field.remove();
    return isDone;
  }
}

function CopyResult({ viva }) {
  const [said, setSaid] = useState("");
  useEffect(() => {
    if (!said) return;
    const timer = setTimeout(() => setSaid(""), 2500);
    return () => clearTimeout(timer);
  }, [said]);
  async function copy() {
    setSaid((await copyText(asText(viva))) ? "Copied" : "The browser did not allow it");
  }
  return (
    <button type="button" onClick={copy}>
      <Copy />
      {said || "Copy as text"}
    </button>
  );
}
