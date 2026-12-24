import { useMemo, useState } from "react";
import { api } from "../api.js";
import { useAnswer } from "../hooks.js";
import { LEVELS } from "../words.js";
import Dialog from "./Dialog.jsx";
import { Search } from "./Icons.jsx";
import { Level } from "./Questions.jsx";
import Rich from "./Rich.jsx";

const AT_ONCE = 30;

/** All questions that were found and are not asked. The teacher can look through them and take some in. */
export default function Bank({ viva, change, onClose }) {
  const { answer: spare, error } = useAnswer(() => api.spare(viva.id), [viva.id]);
  const [isOwn, setIsOwn] = useState(false);
  const [wanted, setWanted] = useState("");
  const [area, setArea] = useState("");
  const [level, setLevel] = useState("");
  const [most, setMost] = useState(AT_ONCE);

  const areas = useMemo(() => [...new Set(spare?.map((question) => question.area))].sort(), [spare]);
  const asked = new Set(viva.questions.map((question) => question.id));
  const words = wanted.trim().toLowerCase();
  const fitting = (spare ?? []).filter(
    (question) =>
      (!area || question.area === area) &&
      (!level || question.level === Number(level)) &&
      [question.question, question.topic, question.code?.path ?? ""].some((text) => text.toLowerCase().includes(words)),
  );

  return (
    <Dialog title="Add a question" onClose={onClose}>
      <div className="segments wide" role="group" aria-label="Where from">
        <button type="button" aria-pressed={!isOwn} onClick={() => setIsOwn(false)}>
          Found in the code
        </button>
        <button type="button" aria-pressed={isOwn} onClick={() => setIsOwn(true)}>
          In your own words
        </button>
      </div>
      {isOwn ? (
        <OwnQuestion viva={viva} change={change} onDone={onClose} />
      ) : (
        <>
          <div className="toolbar">
            <label className="search">
              <Search />
              <input type="search" placeholder="A word, a function or a file" aria-label="Find a question" value={wanted} onChange={(event) => setWanted(event.target.value)} />
            </label>
            <select aria-label="Area" value={area} onChange={(event) => setArea(event.target.value)}>
              <option value="">All areas</option>
              {areas.map((name) => (
                <option key={name}>{name}</option>
              ))}
            </select>
            <select aria-label="How hard" value={level} onChange={(event) => setLevel(event.target.value)}>
              <option value="">All levels</option>
              {Object.entries(LEVELS).map(([value, name]) => (
                <option key={value} value={value}>
                  {name}
                </option>
              ))}
            </select>
          </div>
          {error && <p className="error">{error}</p>}
          {spare && fitting.length === 0 && <p className="empty">Nothing fits this. Try another word.</p>}
          <ul className="bank">
            {fitting.slice(0, most).map((question) => (
              <Spare key={question.id} question={question} viva={viva} change={change} isIn={asked.has(question.id)} />
            ))}
          </ul>
          {fitting.length > most && (
            <button type="button" className="quiet" onClick={() => setMost(most + AT_ONCE)}>
              Show more of the {fitting.length}
            </button>
          )}
        </>
      )}
    </Dialog>
  );
}

export function Spare({ question, viva, change, isIn }) {
  const [busy, setBusy] = useState(false);
  async function add() {
    setBusy(true);
    await change(api.addQuestion(viva.id, { spare: question.id }));
    setBusy(false);
  }
  return (
    <li>
      <div>
        <p className="question-text">
          <Rich>{question.question}</Rich>
        </p>
        <p className="question-about">
          <Level level={question.level} />
          <span>{question.area}</span>
          {question.code && <span className="path">{question.code.path}</span>}
        </p>
      </div>
      <button type="button" className="small" disabled={busy || isIn} onClick={add}>
        {isIn ? "Added" : "Add"}
      </button>
    </li>
  );
}

function OwnQuestion({ viva, change, onDone }) {
  const [question, setQuestion] = useState("");
  const [points, setPoints] = useState("");
  async function add(event) {
    event.preventDefault();
    const goodAnswer = points.split("\n").map((point) => point.trim()).filter(Boolean).slice(0, 8);
    if (await change(api.addQuestion(viva.id, { question, good_answer: goodAnswer }))) onDone();
  }
  return (
    <form className="own-question" onSubmit={add}>
      <label className="field">
        Question
        <textarea rows={3} required maxLength={600} value={question} onChange={(event) => setQuestion(event.target.value)} />
      </label>
      <label className="field">
        <span>
          What a good answer has in it <span className="optional">if you like</span>
        </span>
        <textarea rows={4} placeholder="One point in each row" value={points} onChange={(event) => setPoints(event.target.value)} />
      </label>
      <button className="primary">Add to the viva</button>
    </form>
  );
}
