const router = require("express").Router();
const { placeOrder, openOrders, moveOn, cancelOrder } = require("../controllers/orderController");
const { protect, kitchenOnly } = require("../middleware/auth");

router.post("/", protect, placeOrder);
router.get("/", protect, kitchenOnly, openOrders);
router.put("/:id/next", protect, moveOn);
router.delete("/:id", protect, cancelOrder);

module.exports = router;
