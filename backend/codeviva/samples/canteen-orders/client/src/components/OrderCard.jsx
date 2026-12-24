const LABELS = { new: "Start cooking", cooking: "Ready", ready: "Collected" };

export default function OrderCard({ order, onNext }) {
  const minutes = Math.round((new Date(order.pickupAt) - Date.now()) / 60000);
  return (
    <article className={minutes < 5 ? "urgent" : ""}>
      <h2>in {minutes} min</h2>
      <ul>
        {order.items.map((item) => (
          <li key={item.dish._id}>
            {item.amount} x {item.dish.name}
          </li>
        ))}
      </ul>
      <button onClick={onNext}>{LABELS[order.status]}</button>
    </article>
  );
}
