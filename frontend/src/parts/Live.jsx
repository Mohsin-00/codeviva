import { useEffect, useRef, useState } from "react";
import { api } from "../api.js";
import { useAnswer, useKeys, useViva } from "../hooks.js";
import { suggestion } from "../insights.js";
import { go, toQuestion, toViva } from "../route.js";
import { MARKS, STYLES, clock, count, markName } from "../words.js";
import Answer from "./Answer.jsx";
import { Message } from "./Frame.jsx";
import { Clock, Eye, EyeOff } from "./Icons.jsx";
import Listing from "./Listing.jsx";
import { Mark } from "./Marks.jsx";
import { Level } from "./Questions.jsx";
import Rich from "./Rich.jsx";

/** The viva itself, one question at a time. */
export default function Live({ id, place }) {
  const { viva, error, change } = useViva(id);
  const [isCovered, setIsCovered] = useState(false); // the student can see the screen
  const { answer: atlas } = useAnswer(() => (viva?.has_map ? api.map(id) : null), [id, viva?.has_map]);

  const question = viva?.questions.find((entry) => entry.place === place);
  const last = viva?.questions.length ?? 0;
  const back = place > 1 ? toQuestion(id, place - 1) : toViva(id);
  const onward = place < last ? toQuestion(id, place + 1) : toViva(id, viva?.questions.some((entry) => entry.mark !== null) ? "result" : "");

  const save = (changes, which = question) => change(api.mark(id, which.id, changes));
  const seconds = useStopwatch(question, (spent, which) => save({ seconds: spent }, which));
  const give = (mark) => {
    const isSame = question.mark === mark;
    save(isSame ? { mark: null } : { mark, seconds: question.mark === null ? seconds : question.seconds });
  };

  useKeys(
    {
      1: () => give(2),
      2: () => give(1),
      3: () => give(0),
      h: () => setIsCovered(!isCovered),
      ArrowLeft: () => go(back),
      ArrowRight: () => go(onward),
    },
    Boolean(question),
  );

  if (!question) {
    if (error) return <Message>{error}</Message>;
    return viva ? (
      <Message>
        There is no such question. <a href={toViva(id)}>Back to the viva</a>
      </Message>
    ) : null;
  }

  const total = viva.questions.reduce((sum, entry) => sum + (entry === question ? seconds : entry.seconds), 0);
  return (
    <div className={isCovered ? "live covered-up" : "live"}>
      <header className="live-head">
        <div className="live-bar">
          <a className="back" href={toViva(id)}>
            <span aria-hidden="true">‹</span> {viva.student}
          </a>
          <Steps viva={viva} place={place} isCovered={isCovered} />
          <span className="time" role="timer" aria-label="Time">
            <Clock />
            <b>{clock(seconds)}</b>
            <span>
              {clock(total)} of {viva.minutes} min
            </span>
          </span>
          <button type="button" className="outline small" aria-pressed={isCovered} title="Key H" onClick={() => setIsCovered(!isCovered)}>
            {isCovered ? <Eye /> : <EyeOff />}
            {isCovered ? "Show the answers" : "Hide the answers"}
          </button>
        </div>
        <div className="live-question">
          <p className="question-about">
            <Level level={question.level} />
            <span>{question.area}</span>
            <span>{STYLES[question.style]}</span>
          </p>
          <h1>
            <Rich>{question.question}</Rich>
          </h1>
        </div>
      </header>

      <main className={isCovered ? "live-main alone" : question.code ? "live-main" : "live-main no-code"}>
        {question.code && <Listing key={question.id} viva={viva} code={question.code} atlas={atlas} />}
        {!isCovered && <Answer key={`answer-${question.id}`} viva={viva} question={question} save={save} change={change} />}
      </main>

      <footer className="live-foot">
        {isCovered ? (
          <p className="covered-note">The keys 1, 2 and 3 still give a mark, without showing it.</p>
        ) : (
          <>
            <Marking question={question} give={give} />
            <Note key={question.id} question={question} save={(note) => save({ note }, question)} />
          </>
        )}
        <nav>
          <a className="button" href={back} aria-label="Back">
            <span aria-hidden="true">‹</span>
          </a>
          <a className="button primary" href={onward}>
            {place < last ? "Next" : "Finish"}
          </a>
        </nav>
      </footer>
      {error && <Message>{error}</Message>}
    </div>
  );
}

function Steps({ viva, place, isCovered }) {
  return (
    <ol className="steps" aria-label="Questions">
      {viva.questions.map((question) => (
        <li key={question.id}>
          <a
            href={toQuestion(viva.id, question.place)}
            aria-current={question.place === place ? "step" : undefined}
            aria-label={`Question ${question.place}${isCovered ? "" : `, ${markName(question.mark)}`}`}
          >
            {question.place}
            <Mark mark={isCovered ? null : question.mark} size={11} label={false} />
          </a>
        </li>
      ))}
    </ol>
  );
}

function Marking({ question, give }) {
  const wrong = question.heard?.mistakes.length ?? 0;
  const suggested = question.mark === null ? suggestion(question.ticks, question.good_answer.length, wrong) : null;
  const ticked = question.ticks.filter((tick) => tick > 0).length;
  return (
    <div className="marking" role="group" aria-label="Mark">
      {MARKS.map(({ value, name }, index) => (
        <button
          key={value}
          type="button"
          className={suggested === value ? "suggested" : undefined}
          title={suggested === value ? `Fits ${count(ticked, "ticked point")}. Key ${index + 1}` : `Key ${index + 1}`}
          aria-pressed={question.mark === value}
          onClick={() => give(value)}
        >
          <Mark mark={value} size={20} label={false} />
          {name}
        </button>
      ))}
    </div>
  );
}

function Note({ question, save }) {
  const [note, setNote] = useState(question.note);
  useSaveOnLeave(note, question.note, save);
  return (
    <input
      className="note"
      aria-label="Note"
      placeholder="Note"
      maxLength={2000}
      value={note}
      onChange={(event) => setNote(event.target.value)}
      onBlur={() => note !== question.note && save(note)}
    />
  );
}

/** Going to the next question takes a field away, so whatever is not saved yet is saved then. */
export function useSaveOnLeave(value, saved, save) {
  const latest = useRef({});
  latest.current = { value, saved, save };
  useEffect(
    () => () => {
      const { value, saved, save } = latest.current;
      if (value !== saved) save(value);
    },
    [],
  );
}

/** How long a question has taken so far. The time stops when it gets its mark. */
function useStopwatch(question, save) {
  const isRunning = question && question.mark === null;
  const before = question?.seconds ?? 0;
  const [now, setNow] = useState(0);
  const latest = useRef(save);
  latest.current = save;

  useEffect(() => {
    if (!isRunning) return;
    const begun = Date.now();
    const spent = () => Math.round((Date.now() - begun) / 1000);
    setNow(0);
    const timer = setInterval(() => setNow(spent()), 1000);
    const keep = () => {
      if (spent() > 0) latest.current(Math.min(before + spent(), 36000), question);
    };
    addEventListener("pagehide", keep);
    return () => {
      clearInterval(timer);
      removeEventListener("pagehide", keep);
      if (!wasMarked.current.has(question.id)) keep();
    };
  }, [question?.id, isRunning]);

  // A question that gets its mark is saved together with its time, and not a second time here.
  const wasMarked = useRef(new Set());
  if (question && !isRunning) wasMarked.current.add(question.id);
  else if (question) wasMarked.current.delete(question.id);

  return isRunning ? before + now : before;
}
