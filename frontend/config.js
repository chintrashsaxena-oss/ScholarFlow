// ScholarFlow Frontend API Configuration
// Uses same-origin ("") locally and on Render, and automatically points
// Vercel (*.vercel.app) deployments to the Render backend service.
const isVercelHost =
  typeof window !== "undefined" && window.location.hostname.endsWith(".vercel.app");

window.SCHOLARFLOW_API_URL =
  window.SCHOLARFLOW_API_URL || (isVercelHost ? "https://scholarflow-w4hm.onrender.com" : "");
