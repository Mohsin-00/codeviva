import { useEffect, useState } from "react";
import { getOpenOrders, nextStep } from "../api";
import OrderCard from "../components/OrderCard";

const EVERY = 10000;

export default function Kitchen() {
  const [orders, setOrders] = useState([]);
  const [filter, setFilter] = useState("all");

  useEffect(() => {
    const load = () => getOpenOrders().then(({ data }) => setOrders(data));
    load();
    const timer = setInterval(load, EVERY);
    return () => clearInterval(timer);
  }, []);

  async function handleNext(id) {
    const { data } = await nextStep(id);
    setOrders(orders.map((order) => (order._id === id ? { ...order, status: data.status } : order)));
  }

  const shown = filter === "all" ? orders : orders.filter((order) => order.status === filter);
  return (
    <main>
      <h1>{shown.length} orders</h1>
      <select value={filter} onChange={(event) => setFilter(event.target.value)}>
        <option value="all">All</option>
        <option value="new">New</option>
        <option value="cooking">Cooking</option>
        <option value="ready">Ready</option>
      </select>
      {shown.map((order, i) => (
        <OrderCard key={i} order={order} onNext={() => handleNext(order._id)} />
      ))}
    </main>
  );
}
