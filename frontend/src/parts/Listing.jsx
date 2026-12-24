import { Fragment, useEffect, useMemo, useRef, useState } from "react";
import { api } from "../api.js";
import { useAnswer, useIsPhone } from "../hooks.js";
import { jumps } from "../mosaic.js";
import { cut, near, withoutComments } from "../rows.js";
import { fileName } from "../words.js";

// Files that were opened stay here, so that going back and forth is quick.
const opened = new Map();

export function openFile(viva, path) {
  const key = `${viva}:${path}`;
  if (!opened.has(key)) {
    const asked = api.file(viva, path).then((file) => file.rows);
    asked.catch(() => opened.delete(key));
    opened.set(key, asked);
  }
  return opened.get(key);
}

/**
 * The student's code. The lines that the question is about are marked.
 *
 * Comments are left out at first. They explain the code, so a student could read the answer off
 * the screen. The name of a function that is called here can be pressed, and opens that function.
 */
export default function Listing({ viva, code, atlas, startHidden = code.hidden }) {
  const [isShown, setIsShown] = useState(!startHidden);
  const [comments, setComments] = useState(false);
  const [isWhole, setIsWhole] = useState(false);
  const [trail, setTrail] = useState([]); // the functions that were opened from here, one after another
  const canOpen = Boolean(atlas) && viva.has_map;

  if (!isShown) {
    return (
      <div className="listing covered">
        <p>The code is covered, because finding it is the question.</p>
        <button type="button" onClick={() => setIsShown(true)}>
          Show the code
        </button>
      </div>
    );
  }

  const last = trail.at(-1);
  const place = last === undefined ? code : placeOf(atlas, last);
  const isAll = isWhole && last === undefined;
  return (
    <figure className="listing">
      <figcaption>
        <span className="trail">
          <Path path={place.path} url={last === undefined ? code.url : ""} />
          {trail.map((tile, index) => (
            <button key={index} type="button" className="quiet" onClick={() => setTrail(trail.slice(0, index + 1))}>
              {atlas.tiles[tile].name}
            </button>
          ))}
        </span>
        <span className="listing-actions">
          {trail.length > 0 && (
            <button type="button" className="quiet" onClick={() => setTrail([])}>
              Back to the question
            </button>
          )}
          {canOpen && trail.length === 0 && (
            <button type="button" className="quiet" aria-pressed={isWhole} onClick={() => setIsWhole(!isWhole)}>
              {isWhole ? "Only this part" : "Whole file"}
            </button>
          )}
          <button type="button" className="quiet" aria-pressed={comments} onClick={() => setComments(!comments)}>
            {comments ? "Hide comments" : "Comments"}
          </button>
        </span>
      </figcaption>
      <Rows
        key={`${place.path}:${place.start}:${isAll}`}
        viva={viva}
        place={place}
        isAll={isAll}
        comments={comments}
        atlas={canOpen ? atlas : null}
        onOpen={(tile) => setTrail([...trail, tile])}
      />
    </figure>
  );
}

/** Where a function is, in the same form as the code of a question. */
export function placeOf(atlas, number) {
  const tile = atlas.tiles[number];
  return { path: atlas.files[tile.file].path, start: tile.start, runs: [[tile.start, tile.end]], focus: [] };
}

function Rows({ viva, place, isAll, comments, atlas, onOpen }) {
  const [more, setMore] = useState(false);
  const isPhone = useIsPhone();
  const box = useRef(null);
  const isFetched = isAll || !place.rows;
  const { answer: file, error } = useAnswer(() => (isFetched ? openFile(viva.id, place.path) : null), [viva.id, place.path, isFetched]);
  const rows = isAll ? file : (place.rows ?? (file && cut(file, place.runs)));
  const leads = useMemo(() => (atlas ? jumps(atlas, place.path) : new Map()), [atlas, place.path]);

  useEffect(() => {
    if (isAll && file) box.current?.querySelector(".focus")?.scrollIntoView({ block: "center" });
  }, [isAll, file]);

  if (error) return <p className="error">{error}</p>;
  if (!rows) return <p className="loading">Opening {fileName(place.path)}…</p>;

  const focus = new Set(place.focus);
  const isShort = isPhone && !more && !isAll && place.focus.length > 0;
  const close = isShort ? near(rows, place.focus) : rows;
  const shown = comments ? close : withoutComments(close);
  const digits = String(rows.at(-1)?.n ?? 1).length;

  return (
    <>
      <ol className={isAll ? "rows all" : "rows"} ref={box} tabIndex={0} aria-label={`Code from ${place.path}`} style={{ "--digits": digits }}>
        {shown.map(({ n, t }, index) => (
          <li key={index} className={n === 0 ? "gap" : focus.has(n) ? "focus" : undefined}>
            <span className="number">{n || "⋮"}</span>
            <span className="line">
              {t.map(([text, kind], piece) => {
                const tile = kind === "f" ? leads.get(`${n}:${text}`) : undefined;
                return tile === undefined ? (
                  <span key={piece} className={kind || undefined}>
                    {text}
                  </span>
                ) : (
                  <button key={piece} type="button" className="f lead" onClick={() => onOpen(tile)} title={`Open ${text}`}>
                    {text}
                  </button>
                );
              })}
            </span>
          </li>
        ))}
      </ol>
      {isPhone && !isAll && place.focus.length > 0 && (more || close.length < rows.length) && (
        <button type="button" className="quiet" onClick={() => setMore(!more)}>
          {more ? "Show less" : "Show more of the code"}
        </button>
      )}
    </>
  );
}

function Path({ path, url }) {
  // A long path may only be broken after a slash.
  const parts = path.split("/").map((part, index) => (
    <Fragment key={index}>
      {index > 0 && "/"}
      {index > 0 && <wbr />}
      {part}
    </Fragment>
  ));
  return url ? (
    <a className="path" href={url} target="_blank" rel="noreferrer">
      {parts}
    </a>
  ) : (
    <span className="path">{parts}</span>
  );
}
