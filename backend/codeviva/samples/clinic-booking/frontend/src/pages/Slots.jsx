import { useEffect, useState } from "react";
import { bookSlot, getSlots } from "../api";
import SlotList from "../components/SlotList";

const REFRESH_MS = 30000;

export default function Slots({ doctorId }) {
  const [day, setDay] = useState(new Date().toISOString().slice(0, 10));
  const [slots, setSlots] = useState([]);
  const [message, setMessage] = useState("");

  useEffect(() => {
    getSlots(doctorId, day).then(setSlots);
  }, [doctorId, day]);

  useEffect(() => {
    setInterval(() => getSlots(doctorId, day).then(setSlots), REFRESH_MS);
  }, []);

  async function handleBook(slot) {
    try {
      await bookSlot(slot.id);
      setSlots((old) => old.filter((other) => other.id !== slot.id));
      setMessage("Booked. We have sent you an email.");
    } catch (problem) {
      setMessage(problem.message);
    }
  }

  return (
    <main>
      <input type="date" value={day} onChange={(e) => setDay(e.target.value)} />
      <SlotList slots={slots} onBook={handleBook} />
      <p>{message}</p>
    </main>
  );
}
