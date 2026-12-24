import { useMemo, useState } from "react";
import { api, isDemo } from "../api.js";
import { useAnswer, useIsPhone, useKeys, useWidth } from "../hooks.js";
import { PARTS, PART_NAMES, layOut, neighbours, shadeOf } from "../mosaic.js";
import { count, fileName } from "../words.js";
import { Spare } from "./Bank.jsx";
import { Close, Search } from "./Icons.jsx";
import Listing, { placeOf } from "./Listing.jsx";
import Rich from "./Rich.jsx";

/** The whole program at a glance: every file a block, every function a tile, every question a pin. */
export default function CodeMap({ viva, atlas, change }) {
  const [open, setOpen] = useState(null);
  const [colour, setColour] = useState("part");
  const [only, setOnly] = useState("");
  const [wanted, setWanted] = useState("");
  useKeys({ Escape: () => setOpen(null) }, open !== null);

  if (!atlas) return <p className="loading">Drawing the map…</p>;

  const people = viva.report.history.people.filter(([, share]) => share >= 0.05).slice(0, 4).map(([name]) => name);
  const words = wanted.trim().toLowerCase();
  const found = words
    ? atlas.tiles.flatMap((tile, number) => (tile.title.toLowerCase().includes(words) ? [number] : []))
    : null;

  return (
    <div className={open === null ? "map-page" : "map-page with-details"}>
      <section>
        <div className="toolbar">
          <label className="search">
            <Search />
            <input
              type="search"
              placeholder="Find a function"
              aria-label="Find a function"
              value={wanted}
              onChange={(event) => setWanted(event.target.value)}
              onKeyDown={(event) => event.key === "Enter" && found?.length && setOpen(found[0])}
            />
          </label>
          {people.length > 1 && (
            <span className="segments" role="group" aria-label="Colours">
              <button type="button" aria-pressed={colour === "part"} onClick={() => (setColour("part"), setOnly(""))}>
                What it does
              </button>
              <button type="button" aria-pressed={colour === "author"} onClick={() => (setColour("author"), setOnly(""))}>
                Who wrote it
              </button>
            </span>
          )}
        </div>
        {found && <Found atlas={atlas} found={found} onOpen={setOpen} />}
        <Drawing viva={viva} atlas={atlas} open={open} onOpen={setOpen} colour={colour} people={people} only={only} found={found} />
        <Legend atlas={atlas} colour={colour} people={people} only={only} onOnly={setOnly} />
      </section>
      {open !== null && <Details key={open} viva={viva} atlas={atlas} number={open} change={change} onOpen={setOpen} />}
    </div>
  );
}

const MOST_FOUND = 8;

function Found({ atlas, found, onOpen }) {
  return (
    <p className="found">
      {found.length === 0 && "No function is called like that."}
      {found.slice(0, MOST_FOUND).map((number) => (
        <button key={number} type="button" className="small" onClick={() => onOpen(number)}>
          {atlas.tiles[number].name}
          <small>{fileName(atlas.files[atlas.tiles[number].file].path)}</small>
        </button>
      ))}
      {found.length > MOST_FOUND && <span>and {found.length - MOST_FOUND} more</span>}
    </p>
  );
}

function colourOf(atlas, tile, colour, people) {
  if (colour === "part") return `${tile.part} shade-${shadeOf(tile.ways)}`;
  const index = people.indexOf(atlas.files[tile.file].author);
  return index < 0 ? "rest shade-0" : `person-${index} shade-1`;
}

const LETTER = 7.4; // pixels, about

function Drawing({ viva, atlas, open, onOpen, colour, people, only, found }) {
  const [ref, width] = useWidth();
  const isPhone = useIsPhone();
  const height = isPhone ? Math.round(width * 1.35) : Math.round(Math.min(720, Math.max(440, width * 0.58)));
  const { files, tiles } = useMemo(() => (width ? layOut(atlas, width, height) : { files: [], tiles: [] }), [atlas, width, height]);
  const near = useMemo(() => (open === null ? null : neighbours(atlas, open)), [atlas, open]);
  const close = near && new Set([open, ...near.calledBy, ...near.calls, ...near.askedBy, ...near.asks]);

  const pinned = new Set(viva.questions.map((question) => question.code?.tile));

  const isDim = (number) => {
    if (close) return !close.has(number);
    if (found) return !found.includes(number);
    if (!only) return false;
    return !colourOf(atlas, atlas.tiles[number], colour, people).startsWith(only);
  };

  function press(event) {
    const number = event.target.closest("[data-tile]")?.dataset.tile;
    onOpen(number === undefined || Number(number) === open ? null : Number(number));
  }

  return (
    <div className="drawing" ref={ref}>
      {width > 0 && (
        <svg width={width} height={height} onClick={press} role="img" aria-label={`Map of the code of ${viva.student}`}>
          {files.map((file) => file.hasLabel && <FileName key={file.number} file={file} path={atlas.files[file.number].path} />)}
          {tiles.map((place, number) => {
            const tile = atlas.tiles[number];
            if (!place || place.w < 0.6 || place.h < 0.6) return null;
            const dim = isDim(number);
            return (
              <g key={number} data-tile={number} className={dim ? "dim" : undefined}>
                <rect
                  className={`tile ${colourOf(atlas, tile, colour, people)}${number === open ? " open" : ""}`}
                  x={place.x}
                  y={place.y}
                  width={place.w}
                  height={place.h}
                >
                  <title>{`${tile.title}, ${count(tile.lines, "line")}`}</title>
                </rect>
                {place.w > 50 && place.h > 24 && (
                  <text x={place.x + 6} y={place.y + 16} className={`tile-name ${colourOf(atlas, tile, colour, people)}`}>
                    {shorten(tile.name, place.w - 10)}
                  </text>
                )}
              </g>
            );
          })}
          {near && <Lines near={near} open={open} tiles={tiles} pinned={pinned} />}
          <Pins viva={viva} tiles={tiles} onOpen={onOpen} isFaint={(number) => close !== null && !close.has(number)} />
        </svg>
      )}
    </div>
  );
}

function shorten(name, room) {
  const letters = Math.floor(room / LETTER);
  return name.length <= letters ? name : letters < 3 ? "" : `${name.slice(0, letters - 1)}…`;
}

const FileName = ({ file, path }) => (
  <text x={file.x + 1} y={file.y + 13} className="file-name">
    {shorten(fileName(path), file.w - 2)}
    <title>{path}</title>
  </text>
);

const PIN = 12;

/** The middle of a tile, or a little below it, so that a pin does not cover the name. */
function middle({ x, y, w, h }) {
  const center = y + h / 2;
  return [x + w / 2, w > 50 ? Math.max(center, Math.min(y + 21 + PIN, y + h - PIN - 1)) : center];
}

/** Arrows from those that call a function, and to those that it calls. */
function Lines({ near, open, tiles, pinned }) {
  const links = [
    ...[...near.calledBy, ...near.askedBy].map((from) => [from, open]),
    ...[...near.calls, ...near.asks].map((to) => [open, to]),
  ].filter(([from, to]) => tiles[from] && tiles[to]);
  return (
    <g className="lines">
      <defs>
        <marker id="arrow" viewBox="0 0 10 10" refX="8" refY="5" markerWidth="5.5" markerHeight="5.5" orient="auto-start-reverse">
          <path d="M0 0 10 5 0 10z" />
        </marker>
      </defs>
      {links.map(([from, to]) => {
        const [x1, y1] = middle(tiles[from]);
        const [x2, y2] = middle(tiles[to]);
        const bend = 0.18;
        const [cx, cy] = [(x1 + x2) / 2 - (y2 - y1) * bend, (y1 + y2) / 2 + (x2 - x1) * bend];
        // The arrow stops in front of a pin, or its head could not be seen.
        const short = pinned.has(to) ? (PIN + 3) / (Math.hypot(x2 - cx, y2 - cy) || 1) : 0;
        const d = `M${x1} ${y1}Q${cx} ${cy} ${x2 - (x2 - cx) * short} ${y2 - (y2 - cy) * short}`;
        return (
          <g key={`${from}-${to}`}>
            <path className="halo" d={d} />
            <path className="arrow" d={d} markerEnd="url(#arrow)" />
          </g>
        );
      })}
    </g>
  );
}

function Pins({ viva, tiles, onOpen, isFaint }) {
  const byTile = new Map();
  for (const question of viva.questions) {
    const tile = question.code?.tile;
    if (tile === null || tile === undefined || !tiles[tile]) continue;
    byTile.set(tile, [...(byTile.get(tile) ?? []), question]);
  }
  return [...byTile].map(([tile, questions]) => {
    const [x, y] = middle(tiles[tile]);
    return questions.map((question, index) => (
      <g
        key={question.id}
        className={isFaint(tile) ? "map-pin dim" : "map-pin"}
        transform={`translate(${x + (index - (questions.length - 1) / 2) * PIN * 1.7} ${y})`}
        onClick={(event) => (event.stopPropagation(), onOpen(tile))}
      >
        <circle r={PIN} />
        <text textAnchor="middle" y="4.500">
          {question.place}
        </text>
        <title>{question.question.replaceAll("`", "")}</title>
      </g>
    ));
  });
}

function Legend({ atlas, colour, people, only, onOnly }) {
  const entries =
    colour === "part"
      ? PARTS.filter((part) => atlas.tiles.some((tile) => tile.part === part)).map((part) => [part, PART_NAMES[part]])
      : people.map((name, index) => [`person-${index}`, name]);
  return (
    <div className="map-legend">
      {entries.map(([key, name]) => (
        <button key={key} type="button" aria-pressed={only === key} onClick={() => onOnly(only === key ? "" : key)}>
          <i className={`swatch ${key} shade-1`} />
          {name}
        </button>
      ))}
      <p>
        {colour === "part"
          ? "A tile is as large as its function is long. The stronger its colour, the more ways lead through it. The numbers are the questions."
          : "A tile has the colour of whoever has written most of its file."}
      </p>
    </div>
  );
}

function Details({ viva, atlas, number, change, onOpen }) {
  const tile = atlas.tiles[number];
  const { path, since, author } = atlas.files[tile.file];
  const near = neighbours(atlas, number);
  const { answer: spare } = useAnswer(() => api.spare(viva.id), [viva.id]);
  const [busy, setBusy] = useState(false);
  const asked = viva.questions.filter((question) => question.code?.tile === number);
  const askedIds = new Set(asked.map((question) => question.id));
  const others = (spare ?? []).filter((question) => question.code?.tile === number && !askedIds.has(question.id));

  async function askSomething() {
    setBusy(true);
    await change(api.addQuestion(viva.id, { tile: number }));
    setBusy(false);
  }

  return (
    <aside className="details" aria-label={tile.name}>
      <header>
        <h2>{tile.title}</h2>
        <button type="button" className="icon-button" onClick={() => onOpen(null)} aria-label="Close">
          <Close />
        </button>
      </header>
      <p>
        {count(tile.lines, "line")} of code
        {tile.ways > 1 && `, ${tile.ways} ways through it`}
        {author && viva.report.history.people.length > 1 && `, mostly by ${author}`}
        {since && `. The file is from ${new Date(since).toLocaleDateString("en-GB", { day: "numeric", month: "long" })}`}.
      </p>
      {near.addresses.length > 0 && (
        <p>
          Answers {near.addresses.map((address) => <code key={address}>{address}</code>)}
        </p>
      )}
      <Neighbours name="Asked by" numbers={near.askedBy} atlas={atlas} onOpen={onOpen} />
      <Neighbours name="Called by" numbers={near.calledBy} atlas={atlas} onOpen={onOpen} />
      <Neighbours name="Calls" numbers={near.calls} atlas={atlas} onOpen={onOpen} />
      <Neighbours name="Asks the server" numbers={near.asks} atlas={atlas} onOpen={onOpen} />
      <Listing viva={viva} code={{ ...placeOf(atlas, number), url: "" }} atlas={atlas} startHidden={false} />
      {asked.length > 0 && (
        <section>
          <h3>In the viva</h3>
          <ul className="asked-here">
            {asked.map((question) => (
              <li key={question.id}>
                <span className={question.mark === null ? "pin small-pin" : "pin small-pin done"}>{question.place}</span>
                <p>
                  <Rich>{question.question}</Rich>
                </p>
              </li>
            ))}
          </ul>
        </section>
      )}
      {others.length > 0 && (
        <section>
          <h3>You could also ask</h3>
          <ul className="bank">
            {others.slice(0, 6).map((question) => (
              <Spare key={question.id} question={question} viva={viva} change={change} />
            ))}
          </ul>
        </section>
      )}
      {!isDemo && (
        <button type="button" disabled={busy} onClick={askSomething}>
          {busy ? "Writing a question…" : asked.length + others.length ? "Ask something general about it" : "Ask about this"}
        </button>
      )}
    </aside>
  );
}

function Neighbours({ name, numbers, atlas, onOpen }) {
  if (numbers.length === 0) return null;
  return (
    <p className="neighbours">
      {name}{" "}
      {numbers.slice(0, 12).map((number) => (
        <button key={number} type="button" className="small" onClick={() => onOpen(number)}>
          {atlas.tiles[number].name}
        </button>
      ))}
      {numbers.length > 12 && ` and ${numbers.length - 12} more`}
    </p>
  );
}
