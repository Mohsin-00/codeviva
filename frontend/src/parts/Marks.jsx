import { markName } from "../words.js";

/** A mark as a disc: full, half full or empty. A question that was not asked yet is a small dot. */
export function Mark({ mark, size = 16, label = true }) {
  return (
    <svg
      className={`mark mark-${mark ?? "none"}`}
      viewBox="0 0 16 16"
      width={size}
      height={size}
      role="img"
      aria-label={label ? markName(mark) : undefined}
      aria-hidden={label ? undefined : true}
    >
      {mark === null || mark === undefined ? (
        <circle cx="8" cy="8" r="2.2" className="fill" />
      ) : (
        <>
          <circle cx="8" cy="8" r="6.8" className="ring" />
          {mark === 2 && <circle cx="8" cy="8" r="7" className="fill" />}
          {mark === 1 && <path d="M8 1a7 7 0 0 1 0 14z" className="fill" />}
        </>
      )}
    </svg>
  );
}

/** The marks of one viva in a row. */
export function Marks({ questions, size = 16 }) {
  return (
    <span className="marks">
      {questions.map((question, index) => (
        <Mark key={index} mark={question.mark} size={size} />
      ))}
    </span>
  );
}
