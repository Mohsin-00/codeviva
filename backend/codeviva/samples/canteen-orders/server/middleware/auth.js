const jwt = require("jsonwebtoken");
const User = require("../models/User");

async function protect(req, res, next) {
  const header = req.headers.authorization;
  if (!header || !header.startsWith("Bearer ")) {
    return res.status(401).json({ message: "Please log in" });
  }
  try {
    const { id } = jwt.verify(header.split(" ")[1], process.env.JWT_SECRET);
    req.user = await User.findById(id).select("-password");
    next();
  } catch (error) {
    res.status(401).json({ message: "Your login is no longer valid" });
  }
}

function kitchenOnly(req, res, next) {
  if (!req.user.isKitchen) {
    return res.status(403).json({ message: "Only for the kitchen" });
  }
  next();
}

module.exports = { protect, kitchenOnly };
