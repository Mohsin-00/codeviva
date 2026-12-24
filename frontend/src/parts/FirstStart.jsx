import { useState } from "react";
import { api } from "../api.js";
import { go, toClass } from "../route.js";
import example from "../example.json";
import Frame from "./Frame.jsx";
import Mosaic from "./Mosaic.jsx";
import Rich from "./Rich.jsx";

/** Before there is any viva: what this is, and three ways to begin. */
export default function FirstStart() {
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");

  async function openSample() {
    setBusy(true);
    try {
      const { course } = await api.addSampleClass();
      go(toClass(course));
      location.reload();
    } catch (problem) {
      setError(problem.message);
      setBusy(false);
    }
  }

  return (
    <Frame
      className="first"
      title="Ask about the code they handed in"
      about={
        <p>
          Paste the link to a student’s repository. CodeViva reads the code, draws a map of it, and writes the questions
          that somebody who knows this code can answer.
        </p>
      }
      actions={
        <>
          <a className="button accent" href="#/new">
            Make a viva
          </a>
          <a className="button outline" href="#/new-class">
            Add a whole class
          </a>
        </>
      }
      aside={
        <figure className="example">
          <Mosaic sketch={example.sketch} width={480} height={250} />
          <figcaption>
            <span>One of ten questions about this project:</span>
            <Rich>{example.question}</Rich>
          </figcaption>
        </figure>
      }
    >
      <section className="try">
        <div>
          <h2>No repository at hand?</h2>
          <p>
            Open the sample class: eight made-up students with small projects in Python, JavaScript, Java, C#, C++ and PHP.
            Two of them have the same code with other names.
          </p>
          {error && (
            <p className="error" role="alert">
              {error}
            </p>
          )}
        </div>
        <button type="button" className="primary" onClick={openSample} disabled={busy}>
          {busy ? "Opening…" : "Open the sample class"}
        </button>
      </section>
    </Frame>
  );
}
