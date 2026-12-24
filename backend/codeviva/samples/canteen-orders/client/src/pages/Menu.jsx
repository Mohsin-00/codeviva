import { useMemo, useState } from "react";
import { sendOrder } from "../api";
import Cart from "../components/Cart";

export default function Menu({ dishes }) {
  const [cart, setCart] = useState({});
  const [pickupAt, setPickupAt] = useState("");
  const [message, setMessage] = useState("");

  const total = useMemo(
    () => dishes.reduce((sum, dish) => sum + dish.price * (cart[dish._id] || 0), 0),
    [dishes],
  );

  function add(dish) {
    setCart((old) => ({ ...old, [dish._id]: (old[dish._id] || 0) + 1 }));
  }

  async function handleOrder() {
    const items = Object.entries(cart).map(([dish, amount]) => ({ dish, amount }));
    try {
      await sendOrder(items, pickupAt);
      setCart({});
      setMessage("Thank you, your order is in the kitchen");
    } catch (error) {
      setMessage(error.response.data.message);
    }
  }

  return (
    <main>
      {dishes.map((dish) => (
        <button key={dish._id} disabled={dish.left === 0} onClick={() => add(dish)}>
          {dish.name}, Rs {dish.price}
        </button>
      ))}
      <input type="time" value={pickupAt} onChange={(e) => setPickupAt(e.target.value)} />
      <Cart cart={cart} dishes={dishes} total={total} onOrder={handleOrder} />
      <p>{message}</p>
    </main>
  );
}
