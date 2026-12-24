const API_URL = "http://localhost:5000/api";

function headers() {
  return {
    "Content-Type": "application/json",
    Authorization: `Bearer ${localStorage.getItem("token")}`,
  };
}

export async function login(email, password) {
  const response = await fetch(`${API_URL}/login`, {
    method: "POST",
    headers: headers(),
    body: JSON.stringify({ email, password }),
  });
  if (!response.ok) throw new Error("Wrong email or password");
  const { token } = await response.json();
  localStorage.setItem("token", token);
}

export async function getSlots(doctorId, day) {
  const response = await fetch(`${API_URL}/doctors/${doctorId}/slots?day=${day}`);
  return response.json();
}

export async function bookSlot(slotId) {
  const response = await fetch(`${API_URL}/bookings`, {
    method: "POST",
    headers: headers(),
    body: JSON.stringify({ slot_id: slotId }),
  });
  const result = await response.json();
  if (!response.ok) throw new Error(result.error);
  return result;
}
