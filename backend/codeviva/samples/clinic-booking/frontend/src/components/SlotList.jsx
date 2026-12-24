export default function SlotList({ slots, onBook }) {
  if (slots.length === 0) return <p>No free slots on this day.</p>;
  return (
    <ul>
      {slots.map((slot, index) => (
        <li key={index}>
          {slot.starts_at.slice(11, 16)}
          <button onClick={() => onBook(slot)}>Book</button>
        </li>
      ))}
    </ul>
  );
}
