const Dish = require("../models/Dish");
const Order = require("../models/Order");

const LAST_ORDER_MINUTES = 30;
const MOST_PER_DISH = 5;

function isTooLate(pickupAt) {
  const minutes = (new Date(pickupAt) - Date.now()) / 60000;
  return minutes < LAST_ORDER_MINUTES;
}

async function placeOrder(req, res) {
  const { items, pickupAt } = req.body;
  if (!items || items.length === 0) {
    return res.status(400).json({ message: "Your order is empty" });
  }
  if (isTooLate(pickupAt)) {
    return res.status(400).json({ message: "The kitchen needs 30 minutes" });
  }

  let total = 0;
  for (const item of items) {
    const dish = await Dish.findById(item.dish);
    if (!dish || dish.left < item.amount || item.amount > MOST_PER_DISH) {
      return res.status(409).json({ message: "This dish is not available any more" });
    }
    dish.left -= item.amount;
    await dish.save();
    total += dish.price * item.amount;
  }

  const order = await Order.create({ student: req.user._id, items, pickupAt, total });
  res.status(201).json(order);
}

async function openOrders(req, res) {
  const orders = await Order.find({ status: { $ne: "collected" } })
    .populate("items.dish")
    .sort({ pickupAt: 1 });
  res.json(orders);
}

const NEXT = { new: "cooking", cooking: "ready", ready: "collected" };

async function moveOn(req, res) {
  const order = await Order.findById(req.params.id);
  if (!order) return res.status(404).json({ message: "No such order" });
  if (!NEXT[order.status]) return res.status(409).json({ message: "This order is finished" });
  order.status = NEXT[order.status];
  await order.save();
  res.json(order);
}

async function cancelOrder(req, res) {
  const order = await Order.findOne({ _id: req.params.id, student: req.user._id });
  if (!order || order.status !== "new") {
    return res.status(409).json({ message: "It is too late to cancel" });
  }
  for (const item of order.items) {
    await Dish.updateOne({ _id: item.dish }, { $inc: { left: item.amount } });
  }
  await order.deleteOne();
  res.json({ cancelled: true });
}

module.exports = { placeOrder, openOrders, moveOn, cancelOrder };
