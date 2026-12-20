"""Executa o pipeline completo em ordem e interrompe no primeiro erro."""

from __future__ import annotations

import argparse
import subprocess
import sys
from pathlib import Path


PIPELINE_DIR = Path(__file__).resolve().parent
# Cada etapa pode ter vários scripts. A linha de base pré-guerra (01b) só
# descarrega na primeira vez; depois é saltada em segundos.
STAGES = [
    ["01_download_firms.py", "01b_firms_baseline.py"],
    ["02_download_ucdp.py", "02c_download_gdelt.py"],
    ["03_reference_data.py"],
    ["04_prepare_analytics.py"],
    ["05_build_mce.py"],
]


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument(
        "--from-stage",
        type=int,
        default=1,
        choices=range(1, 6),
        help="Primeira etapa a executar.",
    )
    parser.add_argument(
        "--to-stage",
        type=int,
        default=5,
        choices=range(1, 6),
        help="Última etapa a executar.",
    )
    args = parser.parse_args()
    if args.from_stage > args.to_stage:
        parser.error("--from-stage não pode ser maior que --to-stage")

    for number, filenames in enumerate(STAGES, start=1):
        if not args.from_stage <= number <= args.to_stage:
            continue
        for filename in filenames:
            command = [sys.executable, str(PIPELINE_DIR / filename)]
            print(f"\n=== Etapa {number}: {filename} ===", flush=True)
            subprocess.run(command, cwd=PIPELINE_DIR.parent, check=True)


if __name__ == "__main__":
    main()

