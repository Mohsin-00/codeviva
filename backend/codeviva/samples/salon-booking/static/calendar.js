const list = document.querySelector("#times");
const day = document.querySelector("#date");
const barber = document.querySelector("#barber");

async function loadTimes() {
  const response = await fetch(`/times/${barber.value}?date=${day.value}`);
  const data = await response.json();
  list.innerHTML = "";
  for (const time of data.times) {
    const label = document.createElement("label");
    label.innerHTML = `<input type="radio" name="time_id" value="${time.id}"> ${time.begins.slice(11, 16)}`;
    list.append(label);
  }
  if (data.times.length == 0) {
    list.textContent = "Nothing free on this day";
  }
}

function updateTotal() {
  let sum = 0;
  for (const box of document.querySelectorAll("input[name=service]:checked")) {
    sum += Number(box.dataset.price);
  }
  document.querySelector("#total").textContent = sum;
}

day.addEventListener("change", loadTimes);
barber.addEventListener("change", loadTimes);
document.addEventListener("change", updateTotal);
loadTimes();
