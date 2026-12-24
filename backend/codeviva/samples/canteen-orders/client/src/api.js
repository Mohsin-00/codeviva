import axios from "axios";

const api = axios.create({ baseURL: "http://localhost:4000/api" });

api.interceptors.request.use((config) => {
  const token = localStorage.getItem("token");
  if (token) config.headers.Authorization = `Bearer ${token}`;
  return config;
});

export const login = (email, password) => api.post("/users/login", { email, password });
export const sendOrder = (items, pickupAt) => api.post("/orders", { items, pickupAt });
export const getOpenOrders = () => api.get("/orders");
export const nextStep = (id) => api.put(`/orders/${id}/next`);
