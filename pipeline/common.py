"""Funções compartilhadas pelo pipeline de dados."""

from __future__ import annotations

import json
import os
import shutil
import sys
from pathlib import Path
from urllib.parse import urlparse

import requests


PIPELINE_DIR = Path(__file__).resolve().parent
PROJECT_DIR = PIPELINE_DIR.parent
if str(PROJECT_DIR) not in sys.path:
    sys.path.insert(0, str(PROJECT_DIR))


def load_dotenv(path=None):
    env_path = Path(path or PIPELINE_DIR / ".env")
    if not env_path.exists():
        return
    for raw_line in env_path.read_text(encoding="utf-8").splitlines():
        line = raw_line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, value = line.split("=", 1)
        os.environ.setdefault(key.strip(), value.strip())


def load_config(path=None):
    config_path = Path(path or PIPELINE_DIR / "config.json")
    config = json.loads(config_path.read_text(encoding="utf-8"))
    output_dir = Path(config["output_data_dir"])
    if not output_dir.is_absolute():
        output_dir = PROJECT_DIR / output_dir
    config["output_data_dir"] = output_dir.resolve()
    for key in ("source_root", "legacy_data_dir"):
        path = Path(config[key])
        if not path.is_absolute():
            path = PROJECT_DIR / path
        config[key] = path.resolve()
    return config


def acled_enabled(config) -> bool:
    """Módulo ACLED opcional, desligado por omissão.

    Liga-se com "use_acled": true em pipeline/config.json ou USE_ACLED=1 no
    ambiente / pipeline/.env (o ambiente tem prioridade). Os termos ACLED
    proíbem redistribuir os dados e usá-los para treinar/testar modelos sem
    autorização escrita: ligue só se tiver essa autorização (docs/ACLED.md).
    """
    load_dotenv()
    env = os.getenv("USE_ACLED")
    if env is not None and env.strip() != "":
        return env.strip().lower() in {"1", "true", "sim", "yes", "on"}
    return bool(config.get("use_acled", config.get("validation_raion", False)))


def require_env(name):
    value = os.getenv(name)
    if not value:
        raise RuntimeError(
            f"Variável {name} ausente. Copie pipeline/.env.example para "
            "pipeline/.env e preencha o valor."
        )
    return value


def download_file(url, destination, headers=None, timeout=120):
    destination = Path(destination)
    destination.parent.mkdir(parents=True, exist_ok=True)
    temporary = destination.with_suffix(destination.suffix + ".part")
    with requests.get(url, headers=headers, stream=True, timeout=timeout) as response:
        response.raise_for_status()
        with temporary.open("wb") as output:
            for chunk in response.iter_content(chunk_size=1024 * 1024):
                if chunk:
                    output.write(chunk)
    temporary.replace(destination)
    return destination


def copy_or_download(local_candidates, url, destination):
    destination = Path(destination)
    for candidate in local_candidates:
        source = Path(candidate)
        if source.exists():
            destination.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(source, destination)
            print(f"[copy] {source} -> {destination}")
            return destination
    if url:
        print(f"[download] {url}")
        return download_file(url, destination)
    candidates = "\n".join(f"  - {Path(item)}" for item in local_candidates)
    raise FileNotFoundError(
        f"Fonte não encontrada para {destination.name}.\n"
        f"Candidatos locais:\n{candidates}\n"
        "Defina a URL correspondente em pipeline/.env."
    )


def filename_from_url(url, fallback):
    if not url:
        return fallback
    return Path(urlparse(url).path).name or fallback
