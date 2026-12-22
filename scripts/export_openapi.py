#!/usr/bin/env python3
"""
FastAPI OpenAPI Spec Exporter & Validator — DerwiGo

Usage:
  1) Validate existing baseline contract (works right now, zero extra deps):
       python scripts/export_openapi.py --validate

  2) Export live schema from FastAPI backend (starting Epik 1 / E1-S1):
       python scripts/export_openapi.py

  3) Custom app import path or output location:
       python scripts/export_openapi.py --app backend.app.main:app --out docs/api/openapi.json

Pure Python Standard Library is used for validation so Epik 0 works with
zero pip installs. Live export dynamically imports FastAPI only when invoked
without --validate.
"""

from __future__ import annotations

import argparse
import importlib
import json
import sys
from pathlib import Path
from typing import Any

ROOT_DIR = Path(__file__).resolve().parent.parent
DEFAULT_OUTPUT = ROOT_DIR / "docs" / "api" / "openapi.json"
DEFAULT_APP_PATH = "backend.app.main:app"
HTTP_METHODS = {"get", "post", "put", "patch", "delete", "options", "head"}


def load_app(app_ref: str) -> Any:
    """Dynamically import a FastAPI app from 'module.path:attribute'."""
    if ":" not in app_ref:
        raise ValueError(
            f"Format --app tidak valid: '{app_ref}'. Gunakan 'module.path:app'."
        )
    module_name, attr_name = app_ref.split(":", 1)

    # Ensure repository root and backend/ are importable
    for candidate in (ROOT_DIR, ROOT_DIR / "backend"):
        candidate_str = str(candidate)
        if candidate.exists() and candidate_str not in sys.path:
            sys.path.insert(0, candidate_str)

    module = importlib.import_module(module_name)
    app = getattr(module, attr_name, None)
    if app is None or not callable(getattr(app, "openapi", None)):
        raise AttributeError(
            f"Objek '{attr_name}' pada '{module_name}' bukan instance FastAPI yang valid."
        )
    return app


def validate_openapi_document(spec_path: Path) -> list[str]:
    """Validate basic OpenAPI 3.x structural integrity using stdlib only."""
    errors: list[str] = []
    if not spec_path.exists():
        return [f"File kontrak tidak ditemukan: {spec_path}"]

    try:
        doc = json.loads(spec_path.read_text(encoding="utf-8"))
    except json.JSONDecodeError as exc:
        return [f"JSON tidak valid pada {spec_path}: {exc}"]

    if not isinstance(doc, dict):
        return ["Root dokumen OpenAPI harus berupa objek JSON."]

    for field in ("openapi", "info", "paths"):
        if field not in doc:
            errors.append(f"Field wajib OpenAPI hilang: '{field}'.")

    openapi_ver = str(doc.get("openapi", ""))
    if not openapi_ver.startswith("3."):
        errors.append(f"Versi OpenAPI harus 3.x, ditemukan: '{openapi_ver}'.")

    info = doc.get("info", {})
    if not isinstance(info, dict) or not info.get("title") or not info.get("version"):
        errors.append("'info.title' dan 'info.version' wajib terisi.")

    paths = doc.get("paths", {})
    if not isinstance(paths, dict) or not paths:
        errors.append("'paths' wajib berupa objek non-kosong.")
        return errors

    operation_ids: set[str] = set()
    endpoint_count = 0
    for route, path_item in paths.items():
        if not route.startswith("/"):
            errors.append(f"Path harus diawali '/': '{route}'.")
        if not isinstance(path_item, dict):
            errors.append(f"Definisi path '{route}' harus berupa objek.")
            continue

        for method, operation in path_item.items():
            if method.lower() not in HTTP_METHODS:
                continue
            endpoint_count += 1
            if not isinstance(operation, dict):
                errors.append(f"Operasi {method.upper()} {route} harus berupa objek.")
                continue
            op_id = operation.get("operationId")
            if op_id:
                if op_id in operation_ids:
                    errors.append(f"Duplikasi operationId ditemukan: '{op_id}'.")
                operation_ids.add(op_id)
            if "responses" not in operation or not isinstance(operation["responses"], dict):
                errors.append(f"Operasi {method.upper()} {route} tidak memiliki 'responses'.")

    # Verify all local $ref targets resolve
    def check_refs(node: Any, location: str) -> None:
        if isinstance(node, dict):
            ref = node.get("$ref")
            if isinstance(ref, str) and ref.startswith("#/"):
                parts = ref[2:].split("/")
                current: Any = doc
                for part in parts:
                    unescaped = part.replace("~1", "/").replace("~0", "~")
                    if isinstance(current, dict) and unescaped in current:
                        current = current[unescaped]
                    else:
                        errors.append(f"$ref rusak di {location}: '{ref}'.")
                        break
            for key, value in node.items():
                check_refs(value, f"{location}.{key}")
        elif isinstance(node, list):
            for idx, item in enumerate(node):
                check_refs(item, f"{location}[{idx}]")

    check_refs(doc, "$")

    if not errors:
        schemas = doc.get("components", {}).get("schemas", {})
        print(
            f"[OK] OpenAPI {openapi_ver} valid: {len(paths)} paths, "
            f"{endpoint_count} operasi, {len(schemas)} schemas -> {spec_path}"
        )
    return errors


def export_from_fastapi(app_ref: str, output_path: Path) -> int:
    """Import FastAPI app and write its generated OpenAPI JSON."""
    try:
        app = load_app(app_ref)
    except ModuleNotFoundError as exc:
        print(
            f"[INFO] Backend FastAPI '{app_ref}' belum ditemukan ({exc}).\n"
            "       Saat ini gunakan baseline 'docs/api/openapi.json' yang sudah tersedia.\n"
            "       Jalankan 'python scripts/export_openapi.py --validate' untuk validasi,\n"
            "       atau jalankan ulang perintah ini setelah E1-S1 membuat backend FastAPI.",
            file=sys.stderr,
        )
        return 1
    except Exception as exc:
        print(f"[ERROR] Gagal memuat FastAPI app '{app_ref}': {exc}", file=sys.stderr)
        return 1

    spec = app.openapi()
    output_path.parent.mkdir(parents=True, exist_ok=True)
    output_path.write_text(
        json.dumps(spec, indent=2, ensure_ascii=False) + "\n",
        encoding="utf-8",
    )
    errors = validate_openapi_document(output_path)
    if errors:
        for err in errors:
            print(f"[ERROR] {err}", file=sys.stderr)
        return 1
    return 0


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Ekspor atau validasi kontrak OpenAPI DerwiGo (docs/api/openapi.json)."
    )
    parser.add_argument(
        "--app",
        default=DEFAULT_APP_PATH,
        help=f"Import path FastAPI app (default: {DEFAULT_APP_PATH})",
    )
    parser.add_argument(
        "--out",
        type=Path,
        default=DEFAULT_OUTPUT,
        help=f"Lokasi output openapi.json (default: {DEFAULT_OUTPUT})",
    )
    parser.add_argument(
        "--validate",
        action="store_true",
        help="Validasi file docs/api/openapi.json tanpa mengimpor FastAPI.",
    )
    args = parser.parse_args()

    if args.validate:
        errors = validate_openapi_document(args.out)
        if errors:
            for err in errors:
                print(f"[ERROR] {err}", file=sys.stderr)
            return 1
        return 0

    return export_from_fastapi(args.app, args.out)


if __name__ == "__main__":
    raise SystemExit(main())
