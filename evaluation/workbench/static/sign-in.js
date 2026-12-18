import { api } from "./ui.js";

const code = document.getElementById("code"), problem = document.getElementById("problem");
document.getElementById("form").addEventListener("submit", async (e) => {
  e.preventDefault();
  problem.textContent = "";
  try {
    await api("/sign-in", { method: "POST", body: { code: code.value } });
    location.replace("/letters.html");
  } catch (error) { problem.textContent = error.message; code.select(); }
});
