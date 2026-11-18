export function getTheme(): "dark" | "light" {
  try { return (localStorage.getItem("gp-theme") as "dark" | "light") || "dark"; } catch { return "dark"; }
}
export function applyTheme(t: "dark" | "light") {
  document.documentElement.dataset.theme = t;
  try { localStorage.setItem("gp-theme", t); } catch { /* ignore */ }
  window.dispatchEvent(new CustomEvent("gp-theme", { detail: t }));
}
export const monacoTheme = () => (getTheme() === "light" ? "guardian-blush" : "guardian-navy");
