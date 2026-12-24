import { useState } from "react";
import { api, isDemo } from "../api.js";
import { useAnswer, useViva } from "../hooks.js";
import { isBegun, isHeld, score } from "../insights.js";
import { go, toClass, toQuestion, toViva } from "../route.js";
import { amount, count, day, languages, nameOfClass, percent } from "../words.js";
import CodeMap from "./CodeMap.jsx";
import Frame, { Message } from "./Frame.jsx";
import Mosaic, { MosaicInProgress } from "./Mosaic.jsx";
import Questions from "./Questions.jsx";
import Result from "./Result.jsx";
import SameCode from "./SameCode.jsx";

/** Everything about one student: the questions, the map of the code, what is the same elsewhere, the result. */
export default function VivaPage({ id, tab }) {
  const { viva, error, change } = useViva(id);
  const isReady = viva?.status === "ready";
  const hasMap = isReady && viva.has_map;
  const { answer: atlas } = useAnswer(() => (hasMap ? api.map(id) : null), [id, hasMap]);
  const { answer: alike } = useAnswer(() => (hasMap ? api.alike(id) : null), [id, hasMap, viva?.course]);

  if (!viva) return error ? <Message>{error}</Message> : <Frame title={"\u00a0"} />;

  const views = {
    "": ["Questions", viva.questions.length],
    ...(hasMap && { map: ["Code map"] }),
    ...(hasMap && alike?.length > 0 && { "same-code": ["Same code", alike.length] }),
    ...(isBegun(viva) && { result: ["Result"] }),
  };
  const open = views[tab] ? tab : "";

  return (
    <Frame
      back={{ href: toClass(viva.course), name: nameOfClass(viva.course) }}
      title={viva.student}
      about={<Facts viva={viva} />}
      aside={
        viva.status === "working" ? (
          <MosaicInProgress width={420} height={170} />
        ) : (
          viva.sketch.length > 0 && (
            <a className="band-map" href={toViva(id, "map")} aria-label="Open the code map">
              <Mosaic sketch={viva.sketch} width={420} height={170} />
            </a>
          )
        )
      }
      actions={isReady && <Begin viva={viva} />}
      tabs={
        isReady
          ? Object.entries(views).map(([key, [name, amountOf]]) => ({
              name,
              count: amountOf,
              href: toViva(id, key),
              isOpen: key === open,
            }))
          : []
      }
    >
      {error && <Message>{error}</Message>}
      {viva.status === "working" && <Working step={viva.step} />}
      {viva.status === "failed" && <Failed viva={viva} change={change} />}
      {isReady && open === "" && <Questions viva={viva} atlas={atlas} alike={alike} change={change} />}
      {isReady && open === "map" && <CodeMap viva={viva} atlas={atlas} change={change} />}
      {isReady && open === "same-code" && <SameCode viva={viva} alike={alike} change={change} />}
      {isReady && open === "result" && <Result viva={viva} change={change} />}
      {!isReady && <Remove id={id} course={viva.course} />}
    </Frame>
  );
}

function Facts({ viva }) {
  const { report } = viva;
  return (
    <>
      <p>
        {viva.roll && `${viva.roll}, `}
        {report.url ? (
          <a href={report.url} target="_blank" rel="noreferrer">
            {viva.repo}
          </a>
        ) : (
          viva.repo
        )}
        , {day(viva.created_at)}
      </p>
      {report.lines && (
        <p>
          {amount(report.lines)} lines of {languages(report)} in {count(report.files, "file")}
        </p>
      )}
    </>
  );
}

function Begin({ viva }) {
  const { share, marked } = score(viva.questions);
  const isDone = isHeld(viva);
  const next = viva.questions.find((question) => question.mark === null) ?? viva.questions[0];
  if (!next) return null;
  return (
    <>
      <button type="button" className="accent" onClick={() => go(toQuestion(viva.id, isDone ? 1 : next.place))}>
        {marked === 0 ? "Start the viva" : isDone ? "Go through it again" : `Go on with question ${next.place}`}
      </button>
      {isDone && <span className="band-score">{percent(share)}</span>}
    </>
  );
}

function Working({ step }) {
  return (
    <div className="working" role="status">
      <p className="working-step">{step || "Waiting for a free place"}…</p>
      <p>The questions appear here as soon as they are ready. You can leave this page in the meantime.</p>
    </div>
  );
}

function Failed({ viva, change }) {
  return (
    <div className="working">
      <p className="working-step">{viva.error}</p>
      <button type="button" className="primary" onClick={() => change(api.retry(viva.id))}>
        Try again
      </button>
    </div>
  );
}

export function Remove({ id, course }) {
  const [asked, setAsked] = useState(false);
  const [error, setError] = useState("");
  async function remove() {
    try {
      await api.remove(id);
      go(toClass(course));
    } catch (problem) {
      setError(problem.message);
    }
  }
  return (
    <p className="remove">
      {asked ? (
        <>
          <span>The questions, marks and notes will be gone.</span>
          <button type="button" className="quiet danger" onClick={remove}>
            Delete for good
          </button>
          <button type="button" className="quiet" onClick={() => setAsked(false)}>
            Keep it
          </button>
        </>
      ) : (
        <button type="button" className="quiet" onClick={() => setAsked(true)}>
          {isDemo ? "Remove this viva" : "Delete this viva"}
        </button>
      )}
      {error && <span className="error">{error}</span>}
    </p>
  );
}
