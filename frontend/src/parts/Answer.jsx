import { useEffect, useRef, useState } from "react";
import { api, isDemo } from "../api.js";
import { useAbout } from "../hooks.js";
import { recall, remember } from "../memory.js";
import { GuideRest } from "./Guide.jsx";
import { Check, Mic, Stop } from "./Icons.jsx";
import { useSaveOnLeave } from "./Live.jsx";
import Rich from "./Rich.jsx";

/** What the teacher listens for, and what the student says. Points can be ticked by hand, or by the model. */
export default function Answer({ viva, question, save, change }) {
  const { model } = useAbout();
  const [answer, setAnswer] = useState(question.answer);
  const [busy, setBusy] = useState(false);
  const { heard } = question;
  const ticks = question.good_answer.map((_, index) => question.ticks[index] ?? 0);
  const canCheck = model || (isDemo && question.can_be_heard);
  useSaveOnLeave(answer.trim(), question.answer, (text) => save({ answer: text }, question));

  const toggle = (index) => save({ ticks: ticks.map((tick, other) => (other === index ? (tick === 2 ? 0 : 2) : tick)) });

  async function check() {
    setBusy(true);
    await change(api.hear(viva.id, question.id, answer.trim()));
    setBusy(false);
  }

  return (
    <aside className="answer" aria-label="Answer guide">
      {question.good_answer.length > 0 && (
        <>
          <h2>Listen for</h2>
          <ul className="ticks">
            {question.good_answer.map((point, index) => (
              <li key={index}>
                <button type="button" role="checkbox" aria-checked={ticks[index] === 1 ? "mixed" : ticks[index] === 2} onClick={() => toggle(index)}>
                  <span className={`box box-${ticks[index]}`}>{ticks[index] === 2 && <Check />}</span>
                  <span>
                    <Rich>{point}</Rich>
                    {heard?.points[index]?.words && <q>{heard.points[index].words}</q>}
                  </span>
                </button>
              </li>
            ))}
          </ul>
        </>
      )}

      {heard && <Heard heard={heard} />}

      <div className="said">
        <label htmlFor="said">What the student says</label>
        <Dictation answer={answer} setAnswer={setAnswer} />
        <textarea
          id="said"
          rows={3}
          maxLength={4000}
          placeholder={canCheck ? "A few words are enough. Then check them against the points above." : "Only if you want to keep it."}
          value={answer}
          onChange={(event) => setAnswer(event.target.value)}
          onBlur={() => answer.trim() !== question.answer && save({ answer: answer.trim() })}
        />
        {canCheck && (
          <button type="button" disabled={busy || !answer.trim()} onClick={check}>
            {busy ? "Comparing…" : heard ? "Check it again" : "Check the answer"}
          </button>
        )}
      </div>

      <div className="guide">
        <GuideRest question={question} />
      </div>
    </aside>
  );
}

function Heard({ heard }) {
  return (
    <div className="heard">
      {heard.mistakes.length > 0 && (
        <ul className="mistakes">
          {heard.mistakes.map((mistake, index) => (
            <li key={index}>
              <q>{mistake.words}</q>
              <span>
                <Rich>{mistake.truth}</Rich>
              </span>
            </li>
          ))}
        </ul>
      )}
      {heard.ask_next && (
        <p className="ask-next">
          <b>Ask now</b>
          <Rich>{heard.ask_next}</Rich>
        </p>
      )}
      <p className="fine-print">Compared by {heard.by}. The mark is yours.</p>
    </div>
  );
}

const Recognition = globalThis.SpeechRecognition ?? globalThis.webkitSpeechRecognition;
const LANGUAGES = { "en-US": "English", "ur-PK": "اردو", "hi-IN": "हिन्दी", "ar-SA": "العربية" };

/** Writes down what is spoken, if the browser can do that. */
function Dictation({ answer, setAnswer }) {
  const [isOn, setIsOn] = useState(false);
  const [halfHeard, setHalfHeard] = useState("");
  const [error, setError] = useState("");
  const [language, setLanguage] = useState(recall("speech") ?? "en-US");
  const recognition = useRef(null);
  const text = useRef(answer);
  text.current = answer;

  const stop = () => {
    const running = recognition.current;
    recognition.current = null; // so that `onend` does not start it again
    running?.stop();
    setIsOn(false);
    setHalfHeard("");
  };
  useEffect(() => stop, []);

  function start() {
    const listening = new Recognition();
    listening.lang = language;
    listening.continuous = true;
    listening.interimResults = true;
    listening.onresult = (event) => {
      let open = "";
      for (const result of [...event.results].slice(event.resultIndex)) {
        if (result.isFinal) text.current = `${text.current} ${result[0].transcript.trim()}`.trim();
        else open += result[0].transcript;
      }
      setAnswer(text.current);
      setHalfHeard(open);
    };
    listening.onerror = ({ error: reason }) => {
      if (reason === "no-speech" || reason === "aborted") return;
      setError(reason === "not-allowed" ? "The browser did not allow the microphone." : `The browser could not listen (${reason}).`);
      stop();
    };
    // Browsers stop by themselves after a pause. Students make pauses.
    listening.onend = () => recognition.current === listening && listening.start();
    recognition.current = listening;
    setError("");
    setIsOn(true);
    listening.start();
  }

  if (!Recognition || isDemo) return null;
  return (
    <div className="dictation">
      <button type="button" className={isOn ? "small listening" : "small"} aria-pressed={isOn} onClick={isOn ? stop : start}>
        {isOn ? <Stop /> : <Mic />}
        {isOn ? "Stop" : "Listen"}
      </button>
      <select
        aria-label="Language"
        value={language}
        disabled={isOn}
        onChange={(event) => {
          setLanguage(event.target.value);
          remember("speech", event.target.value);
        }}
      >
        {Object.entries(LANGUAGES).map(([code, name]) => (
          <option key={code} value={code}>
            {name}
          </option>
        ))}
      </select>
      {error && <span className="error-text">{error}</span>}
      {isOn && (
        <p className="fine-print">
          {halfHeard || "Your browser writes down what it hears. Chrome sends the sound to Google for that, so ask the student first."}
        </p>
      )}
    </div>
  );
}
