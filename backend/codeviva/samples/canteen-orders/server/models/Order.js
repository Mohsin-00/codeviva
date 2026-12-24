const mongoose = require("mongoose");

const orderSchema = new mongoose.Schema(
  {
    student: { type: mongoose.Schema.Types.ObjectId, ref: "User", required: true },
    items: [
      {
        dish: { type: mongoose.Schema.Types.ObjectId, ref: "Dish", required: true },
        amount: { type: Number, default: 1, min: 1 },
      },
    ],
    pickupAt: { type: Date, required: true },
    status: { type: String, enum: ["new", "cooking", "ready", "collected"], default: "new" },
    total: { type: Number, required: true },
  },
  { timestamps: true },
);

module.exports = mongoose.model("Order", orderSchema);
