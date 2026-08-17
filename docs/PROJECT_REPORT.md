# Reporte Técnico

## Resumen

Este proyecto implementa un pipeline local para scraping de eventos de fútbol desde WhoScored. El flujo cubre discovery de partidos, descarga de HTML, extracción de eventos embebidos, almacenamiento en SQLite, validación de calidad, exportaciones para análisis y visualización en un dashboard local.

La meta no es solo bajar HTMLs, sino construir una base de eventos reutilizable y auditable.

## Qué hacemos

El pipeline actualmente permite:

1. Descubrir torneos, stages y partidos desde URLs seed de WhoScored.
2. Descargar páginas de partido.
3. Extraer `matchCentreData` y los eventos embebidos.
4. Normalizar esos eventos a un esquema interno.
5. Guardar:
   - torneos
   - equipos
   - jugadores
   - partidos
   - eventos
   - checks de calidad
   - corridas del pipeline
6. Exportar datos en formatos orientados a análisis o modelado.
7. Visualizar avance del scraping y detalle de partidos.

## Cómo lo hacemos

## 1. Discovery

Entrada:

- una URL seed de torneo, temporada o stage

Proceso:

- `src/workflow.py` detecta stages
- intenta vistas `show` y `fixtures`
- extrae links de partidos tanto desde anchors HTML como desde bloques Hypernova

Salida:

- lista deduplicada de URLs de partido

## 2. Descarga

Archivo principal:

- `src/scraper.py`

Proceso:

- usa `requests.Session`
- descarga HTML con headers de navegador
- detecta señales básicas de bloqueo o Cloudflare
- opcionalmente guarda HTML local

## 3. Extracción de eventos

Proceso:

- busca JSON embebido tipo `matchCentreData`
- localiza recursivamente `events`
- parsea cada evento a un formato interno con:
  - `match_id`
  - `event_index`
  - `minute`
  - `second`
  - `team_id`
  - `player_id`
  - `action_type`
  - `outcome`
  - coordenadas
  - `raw`

## 4. Persistencia

Archivo principal:

- `src/db.py`

Base:

- SQLite local

Tablas relevantes:

- `tournament_catalog`
- `match_catalog`
- `teams`
- `players`
- `matches`
- `match_events`
- `quality_checks`
- `scrape_runs`

Ventajas:

- fácil de mover entre máquinas
- no requiere infraestructura remota
- suficiente para iterar rápido

## 5. Calidad

El pipeline registra checks mínimos por partido:

- existe `match_id`
- hay eventos
- aparecen al menos dos equipos
- aparecen jugadores
- el rango de minutos es razonable

Estados:

- `ok`
- `partial`
- `empty`

Esto permite distinguir entre:

- partido correctamente parseado
- partido incompleto
- HTML sin eventos

## 6. Exportaciones

Actualmente existen cuatro salidas principales:

### Formato normalizado

Uso:

- debugging
- análisis interno

### Formato Wyscout-like

Uso:

- comparar contra datasets de referencia
- probar pipelines analíticos pensados para Wyscout

### CSV enriquecido tipo Alejandro

Uso:

- preprocesamiento para modelos secuenciales
- features como:
  - `zone_s`
  - `zone_e`
  - `dt_bin`
  - `team_tok`
  - `player_role_tok`
  - `is_success`
  - `score_diff`

### JSON base tipo Alejandro/Wyscout

Uso:

- compartir un partido puntual
- validación externa de estructura

## Dashboard

La app de Streamlit expone dos módulos:

### Estado del pipeline

Permite ver:

- torneos detectados
- torneos verificados
- partidos catalogados
- partidos validados
- corridas recientes
- tabla operativa del catálogo

### Centro del partido

Permite ver:

- resumen del partido
- marcador
- incidencias
- lineups
- estadísticas
- feed de eventos
- mapas de actividad y pizarra

## Cómo correrlo en otro PC

## Requisitos

- Python `3.11+`
- `pip`
- acceso a internet para scraping

## Pasos

1. Clonar el repositorio.
2. Crear entorno virtual.
3. Instalar dependencias.
4. Inicializar SQLite.
5. Ejecutar scraping o cargar HTMLs existentes.
6. Abrir el dashboard.

Comandos:

```bash
git clone <repo>
cd whoscored-scraper
bash scripts/bootstrap.sh
source .venv/bin/activate
python main.py init-db
streamlit run dashboard/app.py
```

## Qué queda pendiente

Puntos conocidos:

- discovery completo de todas las fechas/meses de ciertas temporadas
- alineación exacta de algunos tags y reglas de modelado contra datasets externos
- endurecer aún más anti-bloqueo y rotación de discovery
- empaquetado opcional con Docker si se quiere máxima portabilidad

## Cómo subirlo a GitHub

Estado actual de esta carpeta:

- no está inicializada como repo Git
- no hay remote configurado
- `gh` no está disponible o no está autenticado

Pasos manuales:

```bash
cd /ruta/al/proyecto
git init
git branch -M main
git add .
git commit -m "Initial commit"
git remote add origin https://github.com/TU_USUARIO/TU_REPO.git
git push -u origin main
```

Alternativa con GitHub CLI:

```bash
gh auth login
gh repo create whoscored-scraper --private --source=. --remote=origin --push
```

## Recomendación operativa

Para compartir el proyecto con otra persona:

1. subir solo código, config y docs
2. no subir `data/whoscored.sqlite`
3. no subir virtualenvs
4. subir uno o dos archivos de muestra en `data/ale_data/` solo si son útiles como referencia
5. pedir que la otra persona genere su propia base local
