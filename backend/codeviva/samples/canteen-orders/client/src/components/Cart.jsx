export default function Cart({ cart, dishes, total, onOrder }) {
  const chosen = dishes.filter((dish) => cart[dish._id]);
  if (chosen.length === 0) return <p>Nothing chosen yet</p>;
  return (
    <section>
      <ul>
        {chosen.map((dish) => (
          <li key={dish._id}>
            {cart[dish._id]} x {dish.name}
          </li>
        ))}
      </ul>
      <strong>Rs {total}</strong>
      <button onClick={onOrder}>Order</button>
    </section>
  );
}
