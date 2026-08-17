# WhoScored Scraper Pipeline

Pipeline local para descubrir, descargar, normalizar, auditar y visualizar eventos de partidos de fútbol obtenidos desde WhoScored.

El proyecto resuelve cuatro problemas:

1. Descubrir partidos a partir de ligas, torneos, temporadas o stages.
2. Extraer eventos embebidos en el HTML de WhoScored y guardarlos en SQLite.
3. Exportar esos eventos en formatos comparables con Wyscout y con el esquema de trabajo usado por Alejandro.
4. Monitorear avance, calidad y partidos procesados desde un dashboard local en Streamlit.

## Qué incluye

- CLI para scraping y exportación.
- Base SQLite local con catálogo de torneos, partidos, eventos y checks de calidad.
- Exportaciones:
  - formato normalizado propio
  - formato Wyscout-like
  - CSV enriquecido tipo Alejandro
  - JSON base tipo Alejandro/Wyscout por partido
- Dashboard local:
  - estado del pipeline
  - centro del partido

## Estructura

```text
whoscored-scraper/
├── config/
│   └── scrape_plan.json
├── dashboard/
│   ├── app.py
│   └── app_pages/
├── db/
│   └── schema.sql
├── docs/
│   └── PROJECT_REPORT.md
├── notebooks/
│   └── whoscored_catalog_and_status.ipynb
├── scripts/
│   ├── bootstrap.sh
│   └── export_alejandro_like.py
├── src/
│   ├── alejandro_export.py
│   ├── catalog.py
│   ├── dashboard_charts.py
│   ├── dashboard_data.py
│   ├── db.py
│   ├── reference_audit.py
│   ├── scraper.py
│   └── workflow.py
├── data/
│   └── .gitkeep
├── main.py
├── requirements.txt
└── README.md
```

## Requisitos

- Python `3.11+`
- `pip`
- macOS, Linux o Windows

Si vas a usar Playwright en flujos futuros, instala también los browsers:

```bash
python -m playwright install
```

## Instalación rápida

### macOS / Linux

```bash
bash scripts/bootstrap.sh
```

### Windows PowerShell

```powershell
python -m venv .venv
.venv\Scripts\Activate.ps1
python -m pip install --upgrade pip
pip install -r requirements.txt
```

## Ejecución básica

Activa el entorno:

### macOS / Linux

```bash
source .venv/bin/activate
```

### Windows PowerShell

```powershell
.venv\Scripts\Activate.ps1
```

Inicializa la base:

```bash
python main.py init-db
```

Revisa los comandos disponibles:

```bash
python main.py --help
```

## Flujos principales

### 1. Descargar un partido puntual

```bash
python main.py fetch-match "https://www.whoscored.com/Matches/1559093/Live"
```

Con respaldo del HTML:

```bash
python main.py fetch-match \
  "https://www.whoscored.com/Matches/1559093/Live" \
  --output-html data/last-match.html
```

### 2. Registrar un HTML ya descargado

```bash
python main.py register-match-html \
  --html data/last-match.html \
  --match-url "https://www.whoscored.com/Matches/1559093/Live"
```

### 3. Scraping en lote desde una seed

```bash
python main.py scrape-batch \
  --seed-url "https://www.whoscored.com/Regions/247/Tournaments/124/Seasons/4246/international-european-championship" \
  --limit 20 \
  --output-dir data/raw_html_batch/euro2016 \
  --delay-min 3.0 \
  --delay-max 5.0 \
  --discovery-delay 0.8
```

### 4. Scraping multi-torneo desde un plan

```bash
python main.py scrape-plan \
  --plan config/scrape_plan.json \
  --limit-total 50
```

### 5. Estado del pipeline

```bash
python main.py report-status
```

### 6. Auditoría contra referencia externa

```bash
python main.py audit-reference \
  --input data/ale_data/events_European_Championship.json \
  --competition-name "International European Championship 2020" \
  --output data/reports/reference_audit.json
```

## Exportaciones

### CSV normalizado

```bash
python main.py export-events \
  --match-id 1559093 \
  --output data/match_1559093_events.csv
```

### JSON Wyscout-like

```bash
python main.py export-events-json \
  --match-id 1559093 \
  --format wyscout \
  --output data/exports/match_1559093_wyscout.json
```

### CSV enriquecido tipo Alejandro

```bash
python main.py export-alejandro-csv \
  --competition-name "International European Championship 2016" \
  --output data/exports/euro2016_alejandro_like.csv
```

### JSON base tipo Alejandro/Wyscout por partido

```bash
python main.py export-alejandro-json \
  --match-id 1559093 \
  --output data/exports/sample_match_1559093.json
```

## Dashboard local

No se abre con `python dashboard/app.py`.

Se abre con:

```bash
streamlit run dashboard/app.py
```

O explícitamente desde el entorno virtual:

```bash
.venv/bin/streamlit run dashboard/app.py
```

## Estado y calidad de datos

El proyecto registra estados operativos:

- `tournament_catalog.scrape_status`
  - `discovered_navigation_link`
  - `verified_match_events`
- `match_catalog.scrape_status`
  - `fetched_html`
  - `parsed_events`
- `match_catalog.quality_status`
  - `ok`
  - `partial`
  - `empty`

Checks mínimos:

- existe `match_id`
- hay eventos
- aparecen dos equipos
- existen `player_id`
- rango de minutos razonable

## Reproducibilidad en otro PC

Para levantar el proyecto desde cero en otra máquina:

1. Clonar el repo.
2. Crear y activar un virtualenv.
3. Instalar `requirements.txt`.
4. Ejecutar `python main.py init-db`.
5. Correr scraping o registrar HTMLs existentes.
6. Abrir el dashboard con `streamlit run dashboard/app.py`.

SQLite se crea localmente en:

```text
data/whoscored.sqlite
```

No se necesita ningún servicio externo para correr el pipeline local.

## Limitaciones actuales

- WhoScored puede cambiar HTML, endpoints o mecanismos anti-bot sin aviso.
- Discovery de temporadas completas no siempre expone todos los meses de fixtures con una sola vista.
- La equivalencia con datasets de terceros tipo Wyscout/Alejandro es alta en estructura, pero no necesariamente idéntica en todos los tags o reglas de modelado.
- El scraping debe ejecutarse con pausas y límites razonables.

## Publicación en GitHub

En esta máquina no hay repositorio Git inicializado y `gh` no está disponible o no está autenticado, así que no puedo hacer el push remoto por ti desde aquí.

Sí dejé el proyecto listo para subir. Los pasos están en [docs/PROJECT_REPORT.md](docs/PROJECT_REPORT.md) y resumidos abajo:

```bash
cd /ruta/al/proyecto
git init
git branch -M main
git add .
git commit -m "Initial commit"
git remote add origin https://github.com/TU_USUARIO/TU_REPO.git
git push -u origin main
```

Si prefieres usar GitHub CLI:

```bash
gh auth login
gh repo create whoscored-scraper --private --source=. --remote=origin --push
```

## Documentación adicional

- [docs/PROJECT_REPORT.md](docs/PROJECT_REPORT.md)
