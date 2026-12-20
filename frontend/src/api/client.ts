import axios from "axios";

const configuredBaseUrl = import.meta.env.VITE_API_BASE_URL?.trim();

// In local dev without VITE_API_BASE_URL, Vite proxies /api to http://127.0.0.1:8000.
export const apiClient = axios.create({
  baseURL: configuredBaseUrl && configuredBaseUrl.length > 0 ? configuredBaseUrl : "",
  timeout: 10000,
  headers: {
    Accept: "application/json",
  },
});
