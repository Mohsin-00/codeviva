const jwt = require("jsonwebtoken");
const User = require("../models/User");

const signToken = (id) => jwt.sign({ id }, process.env.JWT_SECRET, { expiresIn: "30d" });

async function register(req, res) {
  const { name, email, password } = req.body;
  if (await User.findOne({ email })) {
    return res.status(409).json({ message: "This email is already used" });
  }
  const user = await User.create({ name, email, password });
  res.status(201).json({ name: user.name, token: signToken(user._id) });
}

async function login(req, res) {
  const user = await User.findOne({ email: req.body.email });
  if (user && (await user.matches(req.body.password))) {
    return res.json({ name: user.name, isKitchen: user.isKitchen, token: signToken(user._id) });
  }
  res.status(401).json({ message: "Wrong email or password" });
}

module.exports = { register, login };
