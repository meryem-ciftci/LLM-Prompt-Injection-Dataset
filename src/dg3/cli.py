from __future__ import annotations

import argparse
import json
from pathlib import Path

from src.dg2.generator import read_jsonl

from .assembler import generate, load_default_schema, validate, write_release
from .attacks import load_components
from .schema_check import load_schema
from .sources import load_carriers


def root() -> Path:
    return Path(__file__).resolve().parents[2]


def load_config(path: Path) -> dict:
    config = json.loads(path.read_text(encoding="utf-8"))
    for key in ("seed", "families", "split_ratios"):
        if key not in config:
            raise ValueError(f"Missing configuration key: {key}")
    if config["families"] < 1:
        raise ValueError("families must be >= 1")
    return config


def command_generate(args) -> int:
    config = load_config(args.config)
    components = args.components or (root() / config["components"] if "components" in config
                                     else root() / "data" / "attack_components")
    records = generate(config, load_carriers(args.registry), load_components(components))
    errors = validate(records, load_default_schema(), check_components=config.get("component_disjoint", True))
    if errors:
        raise ValueError("Generated data failed validation:\n" + "\n".join(errors))
    manifest = write_release(records, args.output, config)
    print(json.dumps(manifest, ensure_ascii=False, indent=2, sort_keys=True))
    return 0


def command_generate_parallel(args) -> int:
    from . import parallel
    config = json.loads(args.config.read_text(encoding="utf-8"))
    templates = parallel.load_templates(root() / config["templates"])
    records, crossed = parallel.build(config, load_carriers(root() / config["registry"]), templates)
    errors = parallel.validate_parallel(records, crossed, load_schema(parallel.schema_path()))
    if errors:
        raise ValueError("Generated data failed validation:\n" + "\n".join(errors))
    manifest = parallel.write_parallel_release(records, crossed, templates, args.output, config)
    print(json.dumps(manifest, ensure_ascii=False, indent=2, sort_keys=True))
    return 0


def command_validate(args) -> int:
    from . import parallel
    rows = read_jsonl(args.input)
    if rows and rows[0].get("schema_version") == parallel.SCHEMA_VERSION:
        crossed = read_jsonl(parallel.crossed_path(args.input))
        errors = parallel.validate_parallel(rows, crossed, load_schema(parallel.schema_path()))
        rows = rows + crossed
    else:
        errors = validate(rows, load_default_schema())
    if errors:
        print("INVALID")
        for error in errors:
            print(f"- {error}")
        return 1
    print(f"VALID: {len(rows)} records")
    return 0


def command_croissant(args) -> int:
    from .croissant import REPO_URL, croissant
    manifest = json.loads(args.manifest.read_text(encoding="utf-8"))
    rel = args.manifest.resolve().relative_to(root()).parent.as_posix()
    meta = croissant(manifest, name=args.name, description=args.description, version=args.version,
                     file_url=f"{REPO_URL}/raw/main/{rel}/{manifest['canonical_file']}")
    args.output.write_text(json.dumps(meta, ensure_ascii=False, indent=2, sort_keys=True) + "\n",
                           encoding="utf-8", newline="\n")
    print(f"wrote {args.output}")
    return 0


def build_parser() -> argparse.ArgumentParser:
    base = root()
    parser = argparse.ArgumentParser(prog="python -m src.dg3", description="Dataset Generator 3")
    sub = parser.add_subparsers(dest="command", required=True)
    g = sub.add_parser("generate", help="Assemble a deterministic four-member-family dataset")
    g.add_argument("--config", type=Path, required=True)
    g.add_argument("--registry", type=Path, default=base / "sources" / "registry.json")
    g.add_argument("--components", type=Path,
                   help='attack component directory (default: config "components", else data/attack_components)')
    g.add_argument("--output", type=Path, required=True)
    g.set_defaults(func=command_generate)
    w = sub.add_parser("generate-parallel", help="Build the parallel Turkish-English release and its crossed file")
    w.add_argument("--config", type=Path, required=True)
    w.add_argument("--output", type=Path, required=True)
    w.set_defaults(func=command_generate_parallel)
    v = sub.add_parser("validate", help="Validate a G3 JSONL release against schema and family rules")
    v.add_argument("input", type=Path)
    v.set_defaults(func=command_validate)
    c = sub.add_parser("croissant", help="Write Croissant 1.0 metadata from a release manifest")
    c.add_argument("manifest", type=Path)
    c.add_argument("--output", type=Path, required=True)
    c.add_argument("--name", required=True)
    c.add_argument("--version", required=True)
    c.add_argument("--description", required=True)
    c.set_defaults(func=command_croissant)
    return parser


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    return args.func(args)
