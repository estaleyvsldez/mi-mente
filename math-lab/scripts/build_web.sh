#!/usr/bin/env bash
# Construye la VERSIÓN WEB de MATH LAB (sin servidor) en web/dist/.
#
# El motor matemático y la API corren en Python dentro del navegador (Pyodide,
# en un Web Worker); el progreso se guarda en el navegador (IndexedDB).
# Los archivos binarios se publican con extensión .wasm porque algunos
# visores sólo sirven tipos web conocidos; los bytes no cambian.
#
# Requiere acceso a registry.npmjs.org, pypi.org y cdn.jsdelivr.net.
set -euo pipefail
cd "$(dirname "$0")/.."
ROOT=$(pwd)
OUT=web/dist
PYO_VER=0.27.7
CACHE=web/.cache
rm -rf "$OUT" && mkdir -p "$OUT/pyodide/pkgs" "$CACHE"

echo "▶ Pyodide $PYO_VER (núcleo)"
if [ ! -f "$CACHE/pyodide-$PYO_VER.tgz" ]; then (cd "$CACHE" && npm pack "pyodide@$PYO_VER" -s >/dev/null); fi
tar xzf "$CACHE/pyodide-$PYO_VER.tgz" -C "$CACHE"
for f in pyodide.js pyodide.asm.js pyodide.asm.wasm pyodide-lock.json; do cp "$CACHE/package/$f" "$OUT/pyodide/"; done
cp "$CACHE/package/python_stdlib.zip" "$OUT/pyodide/python_stdlib.wasm"

echo "▶ Paquetes de Python para el navegador"
PYO_PKGS=(sqlite3 pydantic-core pydantic sqlalchemy pyyaml anyio sniffio idna typing-extensions annotated-types)
WHEELS=()
for name in "${PYO_PKGS[@]}"; do
  fn=$(python3 -c "import json,sys;print(json.load(open('$CACHE/package/pyodide-lock.json'))['packages'][sys.argv[1]]['file_name'])" "$name")
  [ -f "$CACHE/$fn" ] || curl -sfSL -o "$CACHE/$fn" "https://cdn.jsdelivr.net/pyodide/v$PYO_VER/full/$fn"
  WHEELS+=("$fn")
done
for spec in fastapi==0.115.12 starlette==0.46.2; do
  ls "$CACHE"/"${spec%%==*}"-*.whl >/dev/null 2>&1 || .venv/bin/pip download -q --no-deps "$spec" -d "$CACHE"
  WHEELS+=("$(basename "$(ls "$CACHE"/"${spec%%==*}"-*.whl | head -1)")")
done
LIST="["
for w in "${WHEELS[@]}"; do cp "$CACHE/$w" "$OUT/pyodide/pkgs/$w.wasm"; LIST+="\"$w.wasm\","; done
LIST="${LIST%,}]"

echo "▶ Código de MATH LAB + currículo precompilado"
STAGE=$(mktemp -d)
mkdir -p "$STAGE/engine" "$STAGE/backend" "$STAGE/curriculum"
cp -r engine/mathlab_engine "$STAGE/engine/"
cp -r backend/app "$STAGE/backend/"
.venv/bin/python - "$STAGE" <<'PY'
import json, sys, pathlib, yaml
stage = pathlib.Path(sys.argv[1])
for src in pathlib.Path("curriculum").rglob("*.yaml"):
    dst = stage / src.with_suffix(".json")
    dst.parent.mkdir(parents=True, exist_ok=True)
    dst.write_text(json.dumps(yaml.safe_load(src.read_text(encoding="utf-8")), ensure_ascii=False), encoding="utf-8")
PY
find "$STAGE" -name "__pycache__" -prune -exec rm -rf {} +
(cd "$STAGE" && python3 -c "
import zipfile, pathlib
with zipfile.ZipFile('$ROOT/$OUT/pyodide/mathlab.wasm', 'w', zipfile.ZIP_DEFLATED) as z:
    for p in sorted(pathlib.Path('.').rglob('*')):
        if p.is_file(): z.write(p, p.as_posix())
")
rm -rf "$STAGE"
cp web/bridge.py "$OUT/pyodide/bridge.py.txt"
sed "s|__WHEELS__|$LIST|" web/pyworker.js > "$OUT/pyworker.js"

echo "▶ Interfaz (modo web)"
(cd frontend && VITE_WEB=1 npx vite build --base ./ --outDir "$ROOT/$OUT/app" --emptyOutDir --logLevel warn)
mv "$OUT/app/assets" "$OUT/assets"
mv "$OUT/app/index.html" "$OUT/index.html"
rmdir "$OUT/app"
# U+FFFD literal (de librerías de Markdown) -> escape equivalente \uFFFD; algunos publicadores lo rechazan.
python3 - "$OUT" <<'PY'
import sys, pathlib
for f in pathlib.Path(sys.argv[1], "assets").glob("*.js"):
    t = f.read_text(encoding="utf-8")
    if "\ufffd" in t:
        f.write_text(t.replace("\ufffd", "\\uFFFD"), encoding="utf-8")
PY
# Página para visores que envuelven el contenido (sin doctype/html/head/body propios).
python3 - "$OUT" <<'PY'
import re, sys, pathlib
out = pathlib.Path(sys.argv[1])
html = (out / "index.html").read_text(encoding="utf-8")
head = re.search(r"<head>(.*)</head>", html, re.S).group(1)
body = re.search(r"<body>(.*)</body>", html, re.S).group(1)
head = re.sub(r'<meta charset[^>]*>|<meta name="viewport"[^>]*>', "", head)
page = ('<meta name="claude:viewport-fit-sides" content="cover">\n' + head.strip() + "\n" + body.strip() + "\n")
(out / "mathlab.html").write_text(page, encoding="utf-8")
PY
du -sh "$OUT"
echo "✔ Versión web lista en $OUT (abre index.html desde un servidor estático)"
