#!/usr/bin/env bash

set -euo pipefail

PYTHON_BIN="${PYTHON_BIN:-python3}"
VENV_DIR="${VENV_DIR:-.venv}"

if ! command -v "$PYTHON_BIN" >/dev/null 2>&1; then
  echo "No se encontró $PYTHON_BIN"
  exit 1
fi

echo "[1/4] Creando virtualenv en $VENV_DIR"
"$PYTHON_BIN" -m venv "$VENV_DIR"

echo "[2/4] Activando virtualenv"
# shellcheck disable=SC1090
source "$VENV_DIR/bin/activate"

echo "[3/4] Actualizando pip"
python -m pip install --upgrade pip

echo "[4/4] Instalando dependencias"
pip install -r requirements.txt

echo
echo "Entorno listo."
echo "Siguiente paso:"
echo "source $VENV_DIR/bin/activate"
echo "python main.py init-db"
