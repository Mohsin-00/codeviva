import { useMemo, useState } from "react";
import { api, isDemo } from "../api.js";
import { useAnswer, useIsPhone, useVivas } from "../hooks.js";
import { classResults, isBegun, isHeld, score } from "../insights.js";
import { recall, remember } from "../memory.js";
import { courseOf, go, toClass, toViva } from "../route.js";
import { amount, cameAtOnce, count, listed, nameOfClass, percent } from "../words.js";
import ClassResults from "./ClassResults.jsx";
import FirstStart from "./FirstStart.jsx";
import Frame, { Message } from "./Frame.jsx";
import { Bolt, Search, Table, Twins, Wall } from "./Icons.jsx";
import { Marks } from "./Marks.jsx";
import Mosaic, { MosaicInProgress } from "./Mosaic.jsx";

/** One class: a wall with a picture for every project, and what the marks say about all of them. */
export default function ClassPage({ course: name, tab }) {
  const { vivas, error, reload } = useVivas();

  if (!vivas) return error ? <Message retry={reload}>{error}</Message> : <Frame title={"\u00a0"} />;
  if (vivas.length === 0) return <FirstStart />;

  const courses = [...new Set(vivas.map((viva) => viva.course))];
  const wanted = name === null ? recall("class") : courseOf(name);
  const course = courses.includes(wanted) ? wanted : courses[0];
  remember("class", course);
  const own = vivas.filter((viva) => viva.course === course);
  const begun = own.filter(isBegun);

  return (
    <Frame
      title={nameOfClass(course)}
      about={<p>{summary(own)}</p>}
      aside={courses.length > 1 && <Switch courses={courses} open={course} vivas={vivas} />}
      actions={
        !isDemo && (
          <>
            <a className="button outline" href="#/new-class">
              Add a class
            </a>
            {begun.length > 0 && (
              <a className="button outline" href={`/api/marks.csv?${new URLSearchParams({ course })}`} download="marks.csv">
                Download the marks
              </a>
            )}
          </>
        )
      }
      tabs={[
        { name: "Students", href: toClass(course), isOpen: tab !== "results", count: own.length },
        { name: "What the class knows", href: toClass(course, "results"), isOpen: tab === "results" },
      ]}
    >
      {error && <Message retry={reload}>{error}</Message>}
      {tab === "results" ? <ClassResults vivas={own} course={course} /> : <Students key={course} vivas={own} course={course} />}
    </Frame>
  );
}

function summary(vivas) {
  const held = vivas.filter(isHeld).length;
  const working = vivas.filter((viva) => viva.status === "working").length;
  const { share } = classResults(vivas);
  const state = [
    held > 0 && `${count(held, "viva")} held`,
    working > 0 && `${working} being prepared`,
    held === 0 && working === 0 && "No viva held yet",
  ].filter(Boolean);
  const average = share === null ? "" : ` ${percent(share)} of the points on average.`;
  return `${count(vivas.length, "student")}. ${listed(state)}.${average}`;
}

function Switch({ courses, open, vivas }) {
  return (
    <label className="switch">
      Class
      <select value={open} onChange={(event) => go(toClass(event.target.value))}>
        {courses.map((course) => (
          <option key={course} value={course}>
            {nameOfClass(course)} ({vivas.filter((viva) => viva.course === course).length})
          </option>
        ))}
      </select>
    </label>
  );
}

const SORTED = {
  newest: () => 0, // as they come from the server
  name: (a, b) => a.student.localeCompare(b.student),
  score: (a, b) => (score(b.questions).share ?? -1) - (score(a.questions).share ?? -1),
};
const SHOWN = {
  all: () => true,
  ready: (viva) => viva.status === "ready" && !isHeld(viva),
  held: isHeld,
};

function Students({ vivas, course }) {
  const [wanted, setWanted] = useState("");
  const [sort, setSort] = useState("newest");
  const [show, setShow] = useState("all");
  const [view, setView] = useState(recall("view") ?? "wall");
  const isPhone = useIsPhone();

  const ready = vivas.filter((viva) => viva.status === "ready").length;
  const { answer: alike } = useAnswer(() => (ready > 1 ? api.classAlike(course) : {}), [course, ready]);

  const shown = useMemo(() => {
    const words = wanted.trim().toLowerCase();
    return vivas
      .filter(SHOWN[show])
      .filter((viva) => [viva.student, viva.roll, viva.repo].some((text) => text.toLowerCase().includes(words)))
      .sort(SORTED[sort]);
  }, [vivas, wanted, sort, show]);

  const choose = (next) => {
    setView(next);
    remember("view", next);
  };

  return (
    <>
      {vivas.length > 3 && (
        <div className="toolbar">
          <label className="search">
            <Search />
            <input type="search" placeholder="Name, roll number or project" aria-label="Find a student" value={wanted} onChange={(event) => setWanted(event.target.value)} />
          </label>
          <select aria-label="Show" value={show} onChange={(event) => setShow(event.target.value)}>
            <option value="all">All students</option>
            <option value="ready">Still to be held</option>
            <option value="held">Held</option>
          </select>
          <select aria-label="Order" value={sort} onChange={(event) => setSort(event.target.value)}>
            <option value="newest">Newest first</option>
            <option value="name">By name</option>
            <option value="score">Best first</option>
          </select>
          {!isPhone && (
            <span className="segments" role="group" aria-label="View">
              <button type="button" aria-pressed={view === "wall"} onClick={() => choose("wall")} aria-label="Pictures">
                <Wall />
              </button>
              <button type="button" aria-pressed={view === "list"} onClick={() => choose("list")} aria-label="List">
                <Table />
              </button>
            </span>
          )}
        </div>
      )}
      {shown.length === 0 && <p className="empty">Nobody here fits this. Try another word.</p>}
      {view === "list" && !isPhone ? <List vivas={shown} alike={alike} /> : <Pictures vivas={shown} alike={alike} />}
    </>
  );
}

function Pictures({ vivas, alike }) {
  return (
    <ul className="wall">
      {vivas.map((viva) => (
        <li key={viva.id}>
          <a className="student" href={toViva(viva.id)}>
            <Picture viva={viva} />
            <span className="student-text">
              <span className="student-head">
                <strong>{viva.student}</strong>
                <Standing viva={viva} />
              </span>
              <span className="student-project">
                {viva.roll && `${viva.roll}, `}
                {viva.repo.split("/")[1]}
              </span>
              {viva.status === "ready" && <Marks questions={viva.questions} />}
              <Notices viva={viva} alike={alike} />
            </span>
          </a>
        </li>
      ))}
    </ul>
  );
}

function Picture({ viva, ...size }) {
  if (viva.status === "working") return <MosaicInProgress {...size} />;
  if (viva.sketch.length === 0) return <span className="mosaic no-picture" />;
  return <Mosaic sketch={viva.sketch} {...size} />;
}

function Standing({ viva }) {
  if (viva.status !== "ready") return null;
  const { share, marked } = score(viva.questions);
  if (share === null) return <span className="standing ready">Ready</span>;
  if (marked < viva.questions.length) return <span className="standing ready">{`${marked} of ${viva.questions.length}`}</span>;
  return <span className="standing">{percent(share)}</span>;
}

function Notices({ viva, alike }) {
  if (viva.status === "working") return <span className="notice">{viva.step || "Waiting for a free place"}…</span>;
  if (viva.status === "failed") return <span className="notice wrong">{viva.error}</span>;
  const others = alike?.[viva.id] ?? [];
  return (
    <>
      {others.length > 0 && (
        <span className="notice">
          <Twins />
          {count(others[0].functions, "function")} as in {listed(others.slice(0, 2).map((other) => other.student))}
          {others.length > 2 && ` and ${others.length - 2} more`}
        </span>
      )}
      {cameAtOnce(viva.report) && (
        <span className="notice">
          <Bolt />
          Nearly all in one commit
        </span>
      )}
    </>
  );
}

function List({ vivas, alike }) {
  return (
    <div className="scroll">
      <table className="list">
        <thead>
          <tr>
            <th />
            <th>Student</th>
            <th>Project</th>
            <th className="right">Lines</th>
            <th>Marks</th>
            <th className="right">Points</th>
            <th>To look at</th>
          </tr>
        </thead>
        <tbody>
          {vivas.map((viva) => (
            <tr key={viva.id}>
              <td className="list-picture">
                <Picture viva={viva} width={96} height={56} />
              </td>
              <td>
                <a href={toViva(viva.id)}>
                  <strong>{viva.student}</strong>
                </a>
                <small>{viva.roll}</small>
              </td>
              <td>{viva.repo}</td>
              <td className="right">{viva.report.lines ? amount(viva.report.lines) : ""}</td>
              <td>{viva.status === "ready" && <Marks questions={viva.questions} size={14} />}</td>
              <td className="right">
                <Standing viva={viva} />
              </td>
              <td>
                <Notices viva={viva} alike={alike} />
              </td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}
