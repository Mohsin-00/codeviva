const search = document.getElementById("search");
const cards = [...document.querySelectorAll("article")];

function filterCards() {
  const wanted = search.value.toLowerCase();
  cards.forEach((card) => {
    card.hidden = !card.textContent.toLowerCase().includes(wanted);
  });
}

function sendAnswer(id, text, done) {
  fetch("answer.php", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ id, text, done }),
  })
    .then((response) => response.json())
    .then(() => location.reload());
}

search.addEventListener("input", filterCards);
document.addEventListener("submit", (event) => {
  event.preventDefault();
  const form = event.target;
  sendAnswer(form.dataset.id, form.text.value, form.done.checked);
});
