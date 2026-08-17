import argparse
import json
from pathlib import Path

from src.db import EventStore


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="Whoscored event scraper: inicializa DB y descarga datos de partidos."
    )
    parser.add_argument("--db", default="data/whoscored.sqlite", help="Ruta del archivo SQLite")

    subparsers = parser.add_subparsers(dest="command", required=True)

    init_parser = subparsers.add_parser("init-db", help="Inicializar la base de datos")
    init_parser.add_argument("--schema", default=None, help="Ruta al archivo schema.sql")

    fetch_parser = subparsers.add_parser("fetch-match", help="Descargar eventos de un partido de WhoScored")
    fetch_parser.add_argument("url", help="URL del partido en WhoScored")
    fetch_parser.add_argument("--output-html", default=None, help="Guardar HTML descargado en un archivo opcional")

    export_parser = subparsers.add_parser("export-events", help="Exportar eventos guardados a CSV")
    export_parser.add_argument("--match-id", default=None, help="Filtrar por match_id")
    export_parser.add_argument("--output", required=True, help="Ruta del CSV de salida")

    export_json_parser = subparsers.add_parser("export-events-json", help="Exportar eventos guardados a JSON")
    export_json_parser.add_argument("--match-id", default=None, help="Filtrar por match_id")
    export_json_parser.add_argument("--output", required=True, help="Ruta del JSON de salida")
    export_json_parser.add_argument(
        "--format",
        default="normalized",
        choices=["normalized", "wyscout"],
        help="Formato de salida JSON",
    )

    export_ale_parser = subparsers.add_parser(
        "export-alejandro-csv",
        help="Exportar eventos en un CSV enriquecido compatible con el esquema de Alejandro",
    )
    export_ale_parser.add_argument("--match-id", default=None, help="Filtrar por match_id")
    export_ale_parser.add_argument("--competition-name", default=None, help="Nombre exacto del torneo")
    export_ale_parser.add_argument("--competition-like", default=None, help="Filtro LIKE por torneo")
    export_ale_parser.add_argument("--output", required=True, help="Ruta del CSV de salida")

    export_ale_json_parser = subparsers.add_parser(
        "export-alejandro-json",
        help="Exportar un partido a JSON base tipo Wyscout/Alejandro",
    )
    export_ale_json_parser.add_argument("--match-id", required=True, help="match_id a exportar")
    export_ale_json_parser.add_argument("--output", required=True, help="Ruta del JSON de salida")

    catalog_parser = subparsers.add_parser("export-tournaments", help="Exportar catálogo de torneos desde HTML")
    catalog_parser.add_argument("--html", required=True, help="Ruta al HTML de referencia")
    catalog_parser.add_argument("--output", required=True, help="Ruta del CSV de salida")
    catalog_parser.add_argument("--verified-match-id", default=None, help="match_id verificado para marcar el torneo actual")

    sync_tournaments_parser = subparsers.add_parser("sync-tournaments", help="Sincronizar torneos al catálogo interno")
    sync_tournaments_parser.add_argument("--csv", default=None, help="CSV de torneos exportado previamente")
    sync_tournaments_parser.add_argument("--html", default=None, help="HTML de referencia para descubrir torneos")
    sync_tournaments_parser.add_argument("--verified-match-id", default=None, help="match_id verificado al sincronizar desde HTML")

    register_match_parser = subparsers.add_parser("register-match-html", help="Registrar un partido desde HTML ya descargado")
    register_match_parser.add_argument("--html", required=True, help="HTML local del partido")
    register_match_parser.add_argument("--match-url", required=True, help="URL original del partido")

    batch_parser = subparsers.add_parser("scrape-batch", help="Descubrir y scrapear partidos en lote")
    batch_parser.add_argument("--seed-url", required=True, help="URL de temporada o etapa de WhoScored")
    batch_parser.add_argument("--limit", type=int, default=50, help="Máximo de partidos nuevos a scrapear")
    batch_parser.add_argument("--output-dir", default="data/raw_html_batch", help="Directorio para guardar HTMLs")
    batch_parser.add_argument("--delay-min", type=float, default=3.0, help="Delay mínimo entre partidos")
    batch_parser.add_argument("--delay-max", type=float, default=7.0, help="Delay máximo entre partidos")
    batch_parser.add_argument("--discovery-delay", type=float, default=1.0, help="Delay entre páginas de discovery")
    batch_parser.add_argument("--include-existing", action="store_true", help="No saltar partidos ya cargados")

    plan_parser = subparsers.add_parser("scrape-plan", help="Ejecutar un plan de scraping multi-torneo desde JSON")
    plan_parser.add_argument("--plan", default="config/scrape_plan.json", help="Ruta al archivo JSON del plan")
    plan_parser.add_argument("--limit-total", type=int, default=None, help="Máximo total de partidos nuevos a bajar")
    plan_parser.add_argument("--seed-name", default=None, help="Ejecutar solo un seed específico del plan")
    plan_parser.add_argument("--include-existing", action="store_true", help="No saltar partidos ya cargados")

    audit_parser = subparsers.add_parser("audit-reference", help="Auditar un dataset de referencia y compararlo con la DB")
    audit_parser.add_argument("--input", required=True, help="Ruta al JSON de referencia")
    audit_parser.add_argument("--output", default="data/reports/reference_audit.json", help="Ruta al reporte JSON")
    audit_parser.add_argument("--competition-name", default=None, help="Nombre exacto del torneo en match_catalog")
    audit_parser.add_argument("--competition-like", default=None, help="Filtro SQL LIKE para competition_name")

    subparsers.add_parser("report-status", help="Mostrar el estado actual del pipeline")

    return parser


def main() -> None:
    parser = build_parser()
    args = parser.parse_args()

    db_path = Path(args.db)
    store = EventStore(db_path)

    if args.command == "init-db":
        store.initialize(schema_path=args.schema)
        print(f"Base de datos inicializada en {db_path}")
        return

    if args.command == "fetch-match":
        from src.scraper import WhoScoredScraper

        scraper = WhoScoredScraper()
        output_path = Path(args.output_html) if args.output_html else None
        events = scraper.fetch_match_events(args.url, output_path=output_path)
        if not events:
            store.record_scrape_run(
                run_type="fetch_match",
                status="empty",
                source_path=str(output_path) if output_path else None,
                source_url=args.url,
                details={"events_count": 0},
            )
            print("No se encontraron eventos para ese partido.")
            return

        store.insert_events(events)
        store.record_scrape_run(
            run_type="fetch_match",
            status="success",
            source_path=str(output_path) if output_path else None,
            source_url=args.url,
            details={"events_count": len(events)},
        )
        print(f"Guardados {len(events)} eventos para el partido {args.url}")
        return

    if args.command == "export-events":
        exported = store.export_events_csv(output_path=args.output, match_id=args.match_id)
        if not exported:
            print("No hay eventos para exportar con ese filtro.")
            return
        print(f"Exportados {exported} eventos a {args.output}")
        return

    if args.command == "export-events-json":
        exported = store.export_events_json(
            output_path=args.output,
            match_id=args.match_id,
            export_format=args.format,
        )
        if not exported:
            print("No hay eventos para exportar con ese filtro.")
            return
        print(f"Exportados {exported} eventos a {args.output} con formato {args.format}")
        return

    if args.command == "export-alejandro-csv":
        from src.alejandro_export import export_alejandro_like_csv

        exported = export_alejandro_like_csv(
            db_path=db_path,
            output_path=args.output,
            match_id=args.match_id,
            competition_name=args.competition_name,
            competition_like=args.competition_like,
        )
        if not exported:
            print("No hay eventos para exportar con ese filtro.")
            return
        print(f"Exportados {exported} eventos enriquecidos a {args.output}")
        return

    if args.command == "export-alejandro-json":
        from src.alejandro_export import export_alejandro_like_json

        exported = export_alejandro_like_json(
            db_path=db_path,
            output_path=args.output,
            match_id=args.match_id,
        )
        if not exported:
            print("No hay eventos para exportar con ese filtro.")
            return
        print(f"Exportados {exported} eventos base a {args.output}")
        return

    if args.command == "export-tournaments":
        from src.catalog import export_tournament_catalog_csv

        exported = export_tournament_catalog_csv(
            html_path=args.html,
            output_path=args.output,
            verified_match_id=args.verified_match_id,
        )
        if not exported:
            print("No se encontraron torneos en el HTML indicado.")
            return
        print(f"Exportados {exported} torneos a {args.output}")
        return

    if args.command == "sync-tournaments":
        from src.workflow import sync_tournaments_from_csv, sync_tournaments_from_html

        if not args.csv and not args.html:
            parser.error("sync-tournaments requiere --csv o --html")
        if args.csv and args.html:
            parser.error("sync-tournaments acepta solo una fuente: --csv o --html")

        if args.csv:
            synced = sync_tournaments_from_csv(store, args.csv)
            store.record_scrape_run(
                run_type="sync_tournaments",
                status="success",
                source_path=args.csv,
                details={"synced_tournaments": synced, "source_type": "csv"},
            )
            print(f"Sincronizados {synced} torneos desde {args.csv}")
            return

        synced = sync_tournaments_from_html(store, args.html, verified_match_id=args.verified_match_id)
        store.record_scrape_run(
            run_type="sync_tournaments",
            status="success",
            source_path=args.html,
            details={"synced_tournaments": synced, "source_type": "html"},
        )
        print(f"Sincronizados {synced} torneos desde {args.html}")
        return

    if args.command == "register-match-html":
        from src.workflow import register_match_from_html

        result = register_match_from_html(store, args.html, args.match_url)
        match_record = result["match_record"]
        print(
            f"Registrado match_id={match_record['match_id']} "
            f"events={match_record['events_count']} "
            f"quality={match_record['quality_status']}"
        )
        return

    if args.command == "scrape-batch":
        from src.scraper import WhoScoredScraper
        from src.workflow import discover_match_urls_from_stage_urls, discover_stage_urls, scrape_match_batch

        scraper = WhoScoredScraper()
        stage_urls = discover_stage_urls(scraper, args.seed_url)
        match_urls = discover_match_urls_from_stage_urls(
            scraper,
            stage_urls,
            delay_seconds=args.discovery_delay,
        )
        result = scrape_match_batch(
            store=store,
            match_urls=match_urls,
            output_dir=args.output_dir,
            delay_min=args.delay_min,
            delay_max=args.delay_max,
            max_matches=args.limit,
            skip_existing=not args.include_existing,
        )
        result["stage_urls"] = stage_urls
        print(json.dumps(result, ensure_ascii=False, indent=2))
        return

    if args.command == "scrape-plan":
        from src.workflow import scrape_seed_plan

        result = scrape_seed_plan(
            store=store,
            plan_path=args.plan,
            limit_total=args.limit_total,
            seed_name=args.seed_name,
            skip_existing=not args.include_existing,
        )
        print(json.dumps(result, ensure_ascii=False, indent=2))
        return

    if args.command == "audit-reference":
        from src.reference_audit import audit_reference_dataset

        result = audit_reference_dataset(
            store=store,
            input_path=args.input,
            output_path=args.output,
            competition_name=args.competition_name,
            competition_like=args.competition_like,
        )
        print(json.dumps(result, ensure_ascii=False, indent=2))
        return

    if args.command == "report-status":
        status = store.workflow_status()
        print(json.dumps(status, ensure_ascii=False, indent=2))
        return


if __name__ == "__main__":
    main()
