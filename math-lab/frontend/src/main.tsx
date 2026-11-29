import { StrictMode, useEffect, useState, type ReactNode } from "react";
import { createRoot } from "react-dom/client";
import { BrowserRouter, MemoryRouter } from "react-router-dom";
import App from "./App";
import "./index.css";
import { EventsProvider } from "./lib/events";
import { IS_WEB, startWorker } from "./lib/webBridge";

try {
  const t = localStorage.getItem("theme");
  if (t && t !== "auto") document.documentElement.setAttribute("data-theme", t);
} catch {
  /* sin almacenamiento: se usa el tema del sistema */
}

// En la versión web el motor arranca dentro del navegador: se muestra su progreso.
function Boot({ children }: { children: ReactNode }) {
  const [state, setState] = useState<{ ready: boolean; msg: string; error?: string }>({ ready: !IS_WEB, msg: "Iniciando…" });
  useEffect(() => {
    if (!IS_WEB) return;
    startWorker((msg) => setState((s) => ({ ...s, msg })))
      .then(() => setState({ ready: true, msg: "" }))
      .catch((e: Error) => setState({ ready: false, msg: "", error: e.message }));
  }, []);
  if (state.ready) return <>{children}</>;
  return (
    <div className="grid min-h-screen place-items-center px-4">
      <div className="w-full max-w-sm text-center">
        <div className="mx-auto mb-4 grid h-14 w-14 place-items-center rounded-2xl bg-gradient-to-br from-accent to-accent-2 text-2xl font-black text-white">Σ</div>
        <div className="text-xl font-black">MATH LAB</div>
        {state.error ? (
          <p className="mt-3 text-sm text-bad">No se pudo iniciar el motor matemático en este navegador: {state.error}</p>
        ) : (
          <>
            <p className="mt-3 text-sm text-muted">{state.msg}</p>
            <div className="mx-auto mt-4 h-1.5 w-48 overflow-hidden rounded-full bg-surface-2">
              <div className="h-full w-1/3 animate-pulse rounded-full bg-accent" />
            </div>
            <p className="mt-4 text-xs text-muted">La primera vez tarda unos segundos: el motor de Python se ejecuta en tu propio navegador. Tu progreso se guarda en este dispositivo.</p>
          </>
        )}
      </div>
    </div>
  );
}

const Router = IS_WEB ? MemoryRouter : BrowserRouter;

createRoot(document.getElementById("root")!).render(
  <StrictMode>
    <Boot>
      <Router>
        <EventsProvider>
          <App />
        </EventsProvider>
      </Router>
    </Boot>
  </StrictMode>,
);
