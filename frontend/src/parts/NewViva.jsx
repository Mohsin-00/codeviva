import { useEffect, useMemo, useState } from "react";
import { api, isDemo } from "../api.js";
import { readClass } from "../classlist.js";
import { useAbout } from "../hooks.js";
import { recall } from "../memory.js";
import { go, toClass, toViva } from "../route.js";
import { count, nameOfClass } from "../words.js";
import Frame from "./Frame.jsx";

const LENGTHS = [10, 15, 20, 30];

export default function NewViva({ isClass }) {
  const [courses, setCourses] = useState([]);
  useEffect(() => {
    api.vivas().then((vivas) => setCourses([...new Set(vivas.map((viva) => viva.course))].filter(Boolean)), () => {});
  }, []);
  const last = recall("class") ?? "";

  return (
    <Frame
      back={{ href: toClass(last), name: last ? nameOfClass(last) : "All vivas" }}
      title={isClass ? "Add a class" : "New viva"}
      about={
        <p>
          {isClass
            ? "Paste the list of students with their links. The vivas are prepared one after another, while you do something else."
            : "One student, one repository. The questions are usually there within a few seconds."}
        </p>
      }
      tabs={[
        { name: "One student", href: "#/new", isOpen: !isClass },
        { name: "A whole class", href: "#/new-class", isOpen: isClass },
      ]}
    >
      <div className="new">
        {isClass ? <ClassForm courses={courses} /> : <StudentForm courses={courses} last={last} />}
        <WhereTheCodeGoes />
      </div>
    </Frame>
  );
}

function StudentForm({ courses, last }) {
  const [viva, setViva] = useState({ link: "", student: "", roll: "", course: last, minutes: 10, author: "" });
  const [isGroup, setIsGroup] = useState(false);
  const { busy, error, submit } = useSubmit(async () => {
    const { id } = await api.add({ ...viva, author: isGroup ? viva.author : "" });
    go(toViva(id));
  });
  const set = (name) => (event) => setViva({ ...viva, [name]: event.target.value });

  return (
    <form onSubmit={submit}>
      <label className="field">
        Repository on GitHub
        <input
          inputMode="url"
          autoComplete="off"
          spellCheck="false"
          placeholder="https://github.com/student/project"
          required
          maxLength={300}
          value={viva.link}
          onChange={set("link")}
        />
      </label>
      <div className="two-fields">
        <label className="field">
          Student
          <input autoComplete="off" required maxLength={120} value={viva.student} onChange={set("student")} />
        </label>
        <label className="field">
          <span>
            Roll number <span className="optional">if you like</span>
          </span>
          <input autoComplete="off" maxLength={120} value={viva.roll} onChange={set("roll")} />
        </label>
      </div>
      <Course value={viva.course} onChange={set("course")} courses={courses} />
      <Lengths value={viva.minutes} onChange={(minutes) => setViva({ ...viva, minutes })} />
      <label className="check">
        <input type="checkbox" checked={isGroup} onChange={(event) => setIsGroup(event.target.checked)} />
        Group project: only ask about this student’s code
      </label>
      {isGroup && (
        <label className="field">
          Name on the commits
          <input autoComplete="off" required maxLength={120} value={viva.author} onChange={set("author")} />
        </label>
      )}
      <Problem>{error}</Problem>
      <button className="primary" disabled={busy}>
        {busy ? "Starting…" : "Make the questions"}
      </button>
    </form>
  );
}

function ClassForm({ courses }) {
  const [course, setCourse] = useState("");
  const [minutes, setMinutes] = useState(10);
  const [text, setText] = useState("");
  const students = useMemo(() => readClass(text), [text]);
  const wrong = students.filter((student) => student.problem).length;
  const right = students.length - wrong;
  const { busy, error, submit } = useSubmit(async () => {
    const rows = students.filter((student) => !student.problem).map(({ student, roll, link }) => ({ student, roll, link }));
    await api.addClass({ course, minutes, students: rows });
    go(toClass(course));
  });

  return (
    <form onSubmit={submit}>
      <Course value={course} onChange={(event) => setCourse(event.target.value)} courses={courses} required />
      <Lengths value={minutes} onChange={setMinutes} />
      <label className="field">
        Students and links
        <textarea
          rows={8}
          required
          spellCheck="false"
          placeholder={"Ayesha Khan, 70123456, https://github.com/ayesha/shop\nBilal Ahmed, 70123457, https://github.com/bilal/canteen"}
          value={text}
          onChange={(event) => setText(event.target.value)}
        />
      </label>
      <p className="hint">One student in each row. You can copy the rows out of Excel or Google Sheets, in any order of columns.</p>
      {students.length > 0 && (
        <div className="scroll preview">
          <table className="list">
            <thead>
              <tr>
                <th>Student</th>
                <th>Roll number</th>
                <th>Repository</th>
              </tr>
            </thead>
            <tbody>
              {students.map((student, index) => (
                <tr key={index} className={student.problem ? "wrong" : ""}>
                  <td>{student.student || "?"}</td>
                  <td>{student.roll}</td>
                  <td>{student.problem || student.link.replace(/^(https?:\/\/)?(www\.)?github\.com[/:]/i, "")}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
      {wrong > 0 && <p className="hint">{count(wrong, "row")} without a link will be left out.</p>}
      <Problem>{error}</Problem>
      <button className="primary" disabled={busy || right === 0}>
        {busy ? "Starting…" : right > 0 ? `Prepare ${count(right, "viva")}` : "Prepare the vivas"}
      </button>
    </form>
  );
}

function Course({ value, onChange, courses, required }) {
  return (
    <label className="field">
      <span>Class {!required && <span className="optional">if you like</span>}</span>
      <input list="courses" autoComplete="off" required={required} maxLength={120} placeholder="Web Engineering 7A" value={value} onChange={onChange} />
      <datalist id="courses">
        {courses.map((course) => (
          <option key={course} value={course} />
        ))}
      </datalist>
    </label>
  );
}

function Lengths({ value, onChange }) {
  return (
    <fieldset className="field">
      <legend>Length</legend>
      <div className="lengths">
        {LENGTHS.map((minutes) => (
          <label key={minutes}>
            <input type="radio" name="minutes" checked={value === minutes} onChange={() => onChange(minutes)} />
            <span>
              {minutes} min
              <small>{Math.floor(minutes / 2)} questions</small>
            </span>
          </label>
        ))}
      </div>
    </fieldset>
  );
}

function Problem({ children }) {
  return children ? (
    <p className="error" role="alert">
      {children}
    </p>
  ) : null;
}

function useSubmit(act) {
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  async function submit(event) {
    event.preventDefault();
    setBusy(true);
    setError("");
    try {
      await act();
    } catch (problem) {
      setError(problem.message);
      setBusy(false);
    }
  }
  return { busy, error, submit };
}

function WhereTheCodeGoes() {
  const { model } = useAbout();
  return (
    <aside className="where">
      <h2>What happens with the code</h2>
      <ul>
        <li>It is only read. Nothing in the repository is run.</li>
        <li>Passwords and keys in it are covered before anything else sees them.</li>
        <li>{whoWrites(model)}</li>
      </ul>
    </aside>
  );
}

function whoWrites(model) {
  if (isDemo) return "This is a recording. To read a new repository, run CodeViva on your computer.";
  if (!model) return "The questions are made by rule, so the code does not leave this computer.";
  if (model.startsWith("ollama:")) return `The questions are put into words by ${model} on this computer.`;
  return `The questions are put into words by ${model}. Only the functions they are about are sent there, without comments.`;
}
