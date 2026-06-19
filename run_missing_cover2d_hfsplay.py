import argparse
from pathlib import Path

from build_info_csv_from_missing_media_hfsplay import (
    DEFAULT_INPUT_NAME,
    DEFAULT_OUTPUT_NAME,
    run_build,
)


def main() -> int:
    base_dir = Path(__file__).resolve().parent
    default_input = base_dir / DEFAULT_INPUT_NAME
    default_output = base_dir / DEFAULT_OUTPUT_NAME
    default_env = base_dir / ".env"

    parser = argparse.ArgumentParser(
        description="Roda automaticamente a busca HFSPlay usando o missing_cover2d_for_upload.csv da pasta atual."
    )
    parser.add_argument(
        "--input-csv",
        default=str(default_input),
        help=f"CSV de entrada. Default: {default_input}",
    )
    parser.add_argument(
        "--output-csv",
        default=str(default_output),
        help=f"CSV de saida. Default: {default_output}",
    )
    parser.add_argument(
        "--env-file",
        default=str(default_env),
        help=f"Arquivo .env com cookies. Default: {default_env}",
    )
    parser.add_argument(
        "--sleep",
        type=float,
        default=0.7,
        help="Pausa entre requests para evitar bloqueio.",
    )
    args = parser.parse_args()

    input_path = Path(args.input_csv).resolve()
    output_path = Path(args.output_csv).resolve()
    env_path = Path(args.env_file).resolve() if args.env_file else None

    print(f"Input CSV: {input_path}")
    print(f"Output CSV: {output_path}")
    print(f"Env file: {env_path}" if env_path else "Env file: <padrao do ambiente>")

    return run_build(
        input_path,
        output_path,
        env_file=env_path,
        sleep_seconds=args.sleep,
    )


if __name__ == "__main__":
    raise SystemExit(main())
