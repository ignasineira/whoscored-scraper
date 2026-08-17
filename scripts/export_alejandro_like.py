from __future__ import annotations

import argparse

from src.alejandro_export import export_alejandro_like_csv


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="Exporta eventos scrapeados a un CSV enriquecido compatible con el esquema de Alejandro."
    )
    parser.add_argument("--db", default="data/whoscored.sqlite", help="Ruta al SQLite")
    parser.add_argument("--output", required=True, help="Ruta del CSV de salida")
    parser.add_argument("--match-id", default=None, help="Filtrar por match_id")
    parser.add_argument("--competition-name", default=None, help="Nombre exacto del torneo")
    parser.add_argument("--competition-like", default=None, help="Filtro LIKE por torneo")
    return parser


def main() -> None:
    args = build_parser().parse_args()
    exported = export_alejandro_like_csv(
        db_path=args.db,
        output_path=args.output,
        match_id=args.match_id,
        competition_name=args.competition_name,
        competition_like=args.competition_like,
    )
    if not exported:
        print("No hay eventos para exportar con ese filtro.")
        return
    print(f"Exportados {exported} eventos enriquecidos a {args.output}")


if __name__ == "__main__":
    main()
