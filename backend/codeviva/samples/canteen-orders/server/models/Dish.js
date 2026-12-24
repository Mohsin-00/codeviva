const mongoose = require("mongoose");

const dishSchema = new mongoose.Schema({
  name: { type: String, required: true },
  price: { type: Number, required: true },
  left: { type: Number, required: true },
  isVegetarian: { type: Boolean, default: false },
});

module.exports = mongoose.model("Dish", dishSchema);
