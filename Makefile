PYTHON ?= python3
VENV_BIN ?= .venv/bin
STREAMLIT ?= $(VENV_BIN)/streamlit

.PHONY: setup init-db dashboard status help

help:
	@echo "Targets disponibles:"
	@echo "  make setup      -> crea .venv e instala dependencias"
	@echo "  make init-db    -> inicializa data/whoscored.sqlite"
	@echo "  make dashboard  -> abre Streamlit"
	@echo "  make status     -> imprime estado del pipeline"

setup:
	bash scripts/bootstrap.sh

init-db:
	$(PYTHON) main.py init-db

dashboard:
	$(STREAMLIT) run dashboard/app.py

status:
	$(PYTHON) main.py report-status
