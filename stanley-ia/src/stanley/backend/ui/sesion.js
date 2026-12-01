// STANLEY · sesión compartida por todas las páginas (Bloque 12). Sin dependencias.
// El token de sesión vive en sessionStorage (se borra al cerrar la pestaña) y viaja en la
// cabecera X-Stanley-Session: nunca en una cookie (sin riesgo de CSRF) ni en la URL.
"use strict";

(function () {
  const API = "/api/v1";
  const KEY = "stanley.session";
  const BEARER = "stanley.bearer";
  const read = (k) => { try { return sessionStorage.getItem(k) || ""; } catch { return ""; } };
  const write = (k, v) => { try { if (v) sessionStorage.setItem(k, v); else sessionStorage.removeItem(k); } catch { /* sin almacenamiento */ } };

  function safeNext(raw) {
    return raw && raw.startsWith("/") && !raw.startsWith("//") ? raw : "/ordenador";
  }

  function toLogin() {
    write(KEY, "");
    if (location.pathname !== "/acceso") location.assign(`/acceso?next=${encodeURIComponent(location.pathname)}`);
  }

  const S = {
    token: () => read(KEY),
    setToken: (t) => write(KEY, t),
    bearer: () => read(BEARER),
    setBearer: (t) => write(BEARER, t),
    safeNext,
    headers(extra = {}) {
      const h = { "Content-Type": "application/json", ...extra };
      if (S.token()) h["X-Stanley-Session"] = S.token();
      if (S.bearer()) h.Authorization = `Bearer ${S.bearer()}`;
      return h;
    },
    // Respuesta completa {data, meta}
    async raw(path, options = {}) {
      const response = await fetch(API + path, { ...options, headers: S.headers(options.headers) });
      const body = await response.json().catch(() => ({}));
      if (response.status === 401 && !path.startsWith("/auth/login")) { toLogin(); throw new Error("Sesión caducada: inicia sesión"); }
      if (!response.ok) throw new Error(body.error ? body.error.message : `HTTP ${response.status}`);
      return body;
    },
    async api(path, options = {}) {
      return (await S.raw(path, options)).data;
    },
    async logout() {
      try { await S.api("/auth/logout", { method: "POST" }); } catch { /* ya cerrada */ }
      write(KEY, "");
      location.assign("/acceso");
    },
    async mount() {
      if (!S.token()) { toLogin(); return null; }
      const who = document.getElementById("who");
      try {
        const me = await S.api("/auth/me");
        if (who) {
          who.replaceChildren();
          const name = document.createElement("span");
          name.className = "badge";
          name.textContent = `${me.username} · ${me.role}`;
          const out = document.createElement("button");
          out.type = "button";
          out.textContent = "Cerrar sesión";
          out.addEventListener("click", () => S.logout());
          who.append(name, out);
        }
        return me;
      } catch { return null; }
    },
  };
  window.StanleySession = S;
})();
