import { useState } from "react";
import { api, isDemo } from "../api.js";
import { useAbout } from "../hooks.js";
import { byArea } from "../insights.js";
import { toClass, toViva } from "../route.js";
import { LEVELS, STYLES, cameAtOnce, count, listed, markName } from "../words.js";
import Bank from "./Bank.jsx";
import Dialog from "./Dialog.jsx";
import Growth from "./Growth.jsx";
import Guide from "./Guide.jsx";
import { Bolt, Plus, Twins } from "./Icons.jsx";
import Listing from "./Listing.jsx";
import { Mark } from "./Marks.jsx";
import Rich from "./Rich.jsx";
import { Remove } from "./VivaPage.jsx";

/** The questions of a viva before it is held, and what there is to know about the project. */
export default function Questions({ viva, atlas, alike, change }) {
  const [isChoosing, setIsChoosing] = useState(false);
  const [isChanging, setIsChanging] = useState(false);
  return (
    <div className="questions-page">
      <section>
        <ol className="questions">
          {viva.questions.map((question) => (
            <Question key={question.id} question={question} viva={viva} atlas={atlas} change={change} />
          ))}
        </ol>
        <div className="actions">
          <button type="button" className="primary" onClick={() => setIsChoosing(true)}>
            <Plus />
            Add a question
          </button>
        </div>
        <div className="at-the-end">
          <button type="button" className="quiet" onClick={() => setIsChanging(true)}>
            Change name or class
          </button>
          <Remove id={viva.id} course={viva.course} />
        </div>
      </section>
      <aside className="beside">
        <Plan viva={viva} />
        <ToKnow viva={viva} alike={alike} change={change} />
        <Wording viva={viva} />
      </aside>
      {isChanging && <Details viva={viva} change={change} onClose={() => setIsChanging(false)} />}
      {isChoosing && <Bank viva={viva} change={change} onClose={() => setIsChoosing(false)} />}
    </div>
  );
}

function Question({ question, viva, atlas, change }) {
  const [isOpen, setIsOpen] = useState(false);
  const [busy, setBusy] = useState(false);
  const { model } = useAbout();
  const isNew = question.mark === null;
  const canBeReworded = model && !isDemo && isNew && question.written_by === "rules";

  async function reword() {
    setBusy(true);
    await change(api.reword(viva.id, question.id));
    setBusy(false);
  }

  return (
    <li className={isOpen ? "question open" : "question"}>
      <span className={isNew ? "pin" : "pin done"}>{question.place}</span>
      <div className="question-body">
        <p className="question-text">
          <Rich>{question.question}</Rich>
        </p>
        <p className="question-about">
          {!isNew && (
            <b className="given">
              <Mark mark={question.mark} label={false} />
              {markName(question.mark)}
            </b>
          )}
          <Level level={question.level} />
          <span>{question.area}</span>
          <span>{STYLES[question.style]}</span>
          {question.code && <span className="path">{question.code.path}</span>}
        </p>
        {question.note && <p className="question-note">{question.note}</p>}
        <div className="question-actions">
          <button type="button" className="quiet" aria-expanded={isOpen} onClick={() => setIsOpen(!isOpen)}>
            {isOpen ? "Close" : question.code ? "Code and answer" : "Answer"}
          </button>
          {isNew && viva.spare > 0 && (
            <button type="button" className="quiet" onClick={() => change(api.swap(viva.id, question.id))}>
              Swap
            </button>
          )}
          {isNew && viva.questions.length > 1 && (
            <button type="button" className="quiet" onClick={() => change(api.takeOut(viva.id, question.id))}>
              Take out
            </button>
          )}
          {canBeReworded && (
            <button type="button" className="quiet" disabled={busy} onClick={reword}>
              {busy ? "Writing…" : "Better words"}
            </button>
          )}
        </div>
        {isOpen && (
          <div className={question.code ? "side-by-side" : "side-by-side alone"}>
            {question.code && <Listing viva={viva} code={question.code} atlas={atlas} startHidden={false} />}
            <Guide question={question} />
          </div>
        )}
      </div>
    </li>
  );
}

export function Level({ level }) {
  return (
    <span className={`level level-${level}`}>
      <i />
      <i />
      <i />
      {LEVELS[level]}
    </span>
  );
}

function Plan({ viva }) {
  const areas = byArea(viva.questions).sort((a, b) => b.questions.length - a.questions.length);
  const minutes = viva.questions.length * 2;
  return (
    <section>
      <h2>The plan</h2>
      <p>
        {count(viva.questions.length, "question")} for about {minutes} minutes, from easy to hard.
      </p>
      <ul className="areas">
        {areas.map(({ area, questions }) => (
          <li key={area}>
            <span>{area}</span>
            <span className="area-dots">
              {questions.map((question) => (
                <i key={question.id} className={`level-${question.level}`} title={`Question ${question.place}`}>
                  {question.place}
                </i>
              ))}
            </span>
          </li>
        ))}
      </ul>
    </section>
  );
}

function ToKnow({ viva, alike, change }) {
  const { report, members = [] } = viva;
  const [started, setStarted] = useState([]);

  async function add(name) {
    if (await change(api.addMember(viva.id, name))) setStarted([...started, name]);
  }

  return (
    <section>
      <h2>Good to know</h2>
      {alike?.length > 0 && (
        <p className="know">
          <Twins />
          <span>
            {count(alike[0].pairs.length, "function")} {alike[0].pairs.length === 1 ? "does" : "do"} the same steps as in the
            project of {listed(alike.slice(0, 3).map((other) => other.student))}. <a href={toViva(viva.id, "same-code")}>Compare them</a>
          </span>
        </p>
      )}
      {cameAtOnce(report) && (
        <p className="know">
          <Bolt />
          <span>Nearly all of the code arrived in one commit. There can be good reasons for that. Ask how the project came about.</span>
        </p>
      )}
      <Growth history={report.history} />
      {members.length > 0 && !isDemo && (
        <p className="members">
          Also make a viva for
          {members.map((name) => (
            <button key={name} type="button" className="small" onClick={() => add(name)}>
              {name}
            </button>
          ))}
        </p>
      )}
      {started.length > 0 && (
        <p>
          The {started.length === 1 ? "viva" : "vivas"} for {listed(started)} {started.length === 1 ? "is" : "are"} in{" "}
          <a href={toClass(viva.course)}>the class</a>.
        </p>
      )}
      {report.notes.map((note) => (
        <p key={note}>{note}</p>
      ))}
      <p>
        {count(report.findings, "place")} in the code {report.findings === 1 ? "was" : "were"} worth asking about.
      </p>
    </section>
  );
}

function Details({ viva, change, onClose }) {
  const [details, setDetails] = useState({ student: viva.student, roll: viva.roll, course: viva.course });
  const field = (name, label, required = false) => (
    <label className="field">
      {label}
      <input
        required={required}
        maxLength={120}
        value={details[name]}
        onChange={(event) => setDetails({ ...details, [name]: event.target.value })}
      />
    </label>
  );
  async function save(event) {
    event.preventDefault();
    if (await change(api.describe(viva.id, details))) onClose();
  }
  return (
    <Dialog title="Name and class" onClose={onClose}>
      <form className="own-question" onSubmit={save}>
        {field("student", "Student", true)}
        {field("roll", "Roll number")}
        {field("course", "Class")}
        <button className="primary">Save</button>
      </form>
    </Dialog>
  );
}

function Wording({ viva }) {
  return (
    <p className="fine-print">
      {viva.report.model
        ? `The questions were chosen by rule, put into words by ${viva.report.model}, and checked against the code.`
        : "The questions were chosen and written by rule, without a language model."}
    </p>
  );
}
