const express = require("express");
const cors = require("cors");
const mongoose = require("mongoose");
const orderRoutes = require("./routes/orderRoutes");
const userRoutes = require("./routes/userRoutes");

const app = express();
app.use(cors());
app.use(express.json());

app.use("/api/orders", orderRoutes);
app.use("/api/users", userRoutes);

app.use((error, req, res, next) => {
  console.error(error);
  res.status(500).json({ message: "Something went wrong" });
});

const PORT = process.env.PORT || 4000;

mongoose
  .connect(process.env.MONGO_URI || "mongodb://localhost:27017/canteen")
  .then(() => app.listen(PORT, () => console.log(`Canteen on ${PORT}`)));
