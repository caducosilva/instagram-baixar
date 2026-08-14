# -*- coding: utf-8 -*-
"""Reesegrega midias de downloads/ (pasta unica) em downloads/<@usuario>/.

Uso:
  .venv\\Scripts\\python.exe reesegregar_downloads.py
  .venv\\Scripts\\python.exe reesegregar_downloads.py --dry-run
  .venv\\Scripts\\python.exe reesegregar_downloads.py --limit 50

Requer sessao valida (.session/cookies.txt).
"""
from __future__ import annotations

import argparse
import json
import re
import shutil
import sys
import time
from pathlib import Path

from downloader import DEFAULT_OUT, DONE_NAME, safe_username
from instagram_api import resolve_owner
from session import COOKIES_FILE

CACHE_NAME = ".reesegregar_cache.json"
UNKNOWN = "_desconhecido"
MEDIA_EXT = {".mp4", ".mov", ".webm", ".m4a", ".jpg", ".jpeg", ".png", ".webp"}


def _extract_token(name: str) -> str | None:
    """Tenta shortcode ou media_id a partir do nome do ficheiro."""
    stem = Path(name).stem
    # remove sufixos internos do downloader
    stem = re.sub(r"\.(?:__v__|__a__|__merge__|fdash-[^.]+)$", "", stem)
    stem = re.sub(r"(?:__v__|__a__|__merge__)$", "", stem)
    # sidecar: SHORTCODE_1
    m = re.match(r"^([A-Za-z0-9_-]+)_(\d{1,2})$", stem)
    if m and not m.group(1).isdigit():
        return m.group(1)
    # shortcode tipico (tem letra)
    if re.fullmatch(r"[A-Za-z0-9_-]{5,64}", stem) and re.search(r"[A-Za-z]", stem):
        return stem
    # media id numerico longo
    if re.fullmatch(r"\d{10,}", stem):
        return stem
    # CDN facebook: 123_456_789_n -> tenta o meio grande se parecer pk
    parts = stem.split("_")
    for p in parts:
        if re.fullmatch(r"\d{15,}", p):
            return p
    return None


def _load_cache(path: Path) -> dict[str, str]:
    if not path.is_file():
        return {}
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
        return data if isinstance(data, dict) else {}
    except (OSError, json.JSONDecodeError):
        return {}


def _save_cache(path: Path, cache: dict[str, str]) -> None:
    path.write_text(json.dumps(cache, ensure_ascii=False, indent=0), encoding="utf-8")


def _move(src: Path, dest_dir: Path, dry: bool) -> Path:
    dest_dir.mkdir(parents=True, exist_ok=True)
    target = dest_dir / src.name
    if target.exists():
        # evita sobrescrever: adiciona sufixo
        i = 2
        while True:
            alt = dest_dir / f"{src.stem}__{i}{src.suffix}"
            if not alt.exists():
                target = alt
                break
            i += 1
    if not dry:
        shutil.move(str(src), str(target))
    return target


def main() -> int:
    ap = argparse.ArgumentParser(description="Reesegrega downloads por @usuario")
    ap.add_argument("--root", type=Path, default=DEFAULT_OUT)
    ap.add_argument("--dry-run", action="store_true")
    ap.add_argument("--limit", type=int, default=0, help="Processa so N ficheiros")
    ap.add_argument("--sleep", type=float, default=0.35, help="Pausa entre lookups API")
    args = ap.parse_args()

    root: Path = args.root
    if not root.is_dir():
        print(f"Pasta nao existe: {root}")
        return 1
    if not COOKIES_FILE.is_file():
        print("Sem cookies. Abra o app e Conectar Chrome antes.")
        return 1

    cache_path = root / CACHE_NAME
    cache = _load_cache(cache_path)

    files = [
        p
        for p in root.iterdir()
        if p.is_file()
        and p.suffix.lower() in MEDIA_EXT
        and not p.name.startswith(".")
    ]
    files.sort(key=lambda p: p.name.lower())
    if args.limit > 0:
        files = files[: args.limit]

    print(f"Raiz: {root}")
    print(f"Ficheiros na raiz: {len(files)}  dry_run={args.dry_run}")
    print(f"Cache: {len(cache)} entradas")

    moved = 0
    unknown = 0
    errors = 0
    skipped = 0

    for i, path in enumerate(files, start=1):
        token = _extract_token(path.name)
        if not token:
            dest = root / UNKNOWN
            print(f"[{i}/{len(files)}] sem token -> {UNKNOWN}/  {path.name}")
            _move(path, dest, args.dry_run)
            unknown += 1
            moved += 1
            continue

        owner = cache.get(token) if token in cache else None
        if owner is None:
            # IDs numericos neste dump nao resolvem na API media/info (400).
            # Evita milhares de requests inuteis.
            if token.isdigit():
                owner = ""
                cache[token] = ""
            else:
                try:
                    owner = resolve_owner(token, COOKIES_FILE) or ""
                    time.sleep(max(0.0, args.sleep))
                except Exception as exc:  # noqa: BLE001
                    print(f"[{i}/{len(files)}] ERRO {token}: {exc}")
                    errors += 1
                    owner = ""
                cache[token] = owner
                if i % 20 == 0 and not args.dry_run:
                    _save_cache(cache_path, cache)
        else:
            # cache hit (incluindo miss gravado como "")
            pass

        if not owner:
            dest = root / UNKNOWN
            print(f"[{i}/{len(files)}] ? -> {UNKNOWN}/  {path.name}")
            _move(path, dest, args.dry_run)
            unknown += 1
            moved += 1
            continue

        user = safe_username(owner)
        dest = root / user
        print(f"[{i}/{len(files)}] @{user}/  {path.name}")
        _move(path, dest, args.dry_run)
        moved += 1

        # marca shortcode no .baixados da pasta do user
        if not args.dry_run and not token.isdigit():
            done = dest / DONE_NAME
            try:
                existing = set()
                if done.is_file():
                    existing = {
                        ln.strip()
                        for ln in done.read_text(encoding="utf-8", errors="replace").splitlines()
                        if ln.strip()
                    }
                if token not in existing:
                    with done.open("a", encoding="utf-8") as f:
                        f.write(token + "\n")
            except OSError:
                pass

    if not args.dry_run:
        _save_cache(cache_path, cache)

    # move .baixados.txt da raiz para referencia (nao apaga)
    print(
        f"\nConcluido. movidos={moved} desconhecido={unknown} "
        f"erros={errors} skipped={skipped} cache={len(cache)}"
    )
    return 0 if errors == 0 else 2


if __name__ == "__main__":
    sys.exit(main())
