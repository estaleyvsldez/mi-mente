// STANLEY · acceso (inicio de sesión y primer propietario).
"use strict";

const $ = (id) => document.getElementById(id);
const S = window.StanleySession;
const next = S.safeNext(new URLSearchParams(location.search).get("next"));

async function login(username, password) {
  const data = await S.api("/auth/login", { method: "POST", body: JSON.stringify({ username, password }) });
  S.setToken(data.token);
  location.assign(next);
}

async function init() {
  let status;
  try { status = await S.api("/auth/status"); } catch (e) { $("msg").textContent = e.message; return; }
  $(status.configured ? "login-view" : "setup-view").hidden = false;
  $("login-form").addEventListener("submit", async (e) => {
    e.preventDefault();
    $("msg").textContent = "";
    S.setBearer($("l-bearer").value.trim());
    try { await login($("l-user").value.trim(), $("l-pass").value); } catch (err) { $("msg").textContent = err.message; $("l-pass").value = ""; }
  });
  $("setup-form").addEventListener("submit", async (e) => {
    e.preventDefault();
    $("msg").textContent = "";
    if ($("s-pass").value !== $("s-pass2").value) { $("msg").textContent = "Las contraseñas no coinciden"; return; }
    const body = { username: $("s-user").value.trim(), password: $("s-pass").value, display_name: $("s-name").value.trim() || null };
    try {
      await S.api("/auth/bootstrap", { method: "POST", body: JSON.stringify(body) });
      await login(body.username, body.password);
    } catch (err) { $("msg").textContent = err.message; }
  });
}

init();
