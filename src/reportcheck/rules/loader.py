"""Loads a rulebook and rejects anything wrong with it before a single check runs."""
from __future__ import annotations

import json
from dataclasses import dataclass, field
from pathlib import Path

import jsonschema
import yaml

from . import checks  # noqa: F401  (registers every check)
from .base import REGISTRY

RULEBOOK_DIR = Path(__file__).resolve().parents[3] / "rulebooks"
DEFAULT_RULEBOOK = RULEBOOK_DIR / "psg-amcs-v1.yaml"


class RulebookError(Exception):
    pass


@dataclass
class Rulebook:
    id: str
    version: int
    status: str
    rules: list[dict]
    coverage: list[dict]
    off: list[dict] = field(default_factory=list)  # rules with enabled: false

    @property
    def name(self) -> str:
        return f"{self.id} v{self.version}"


def load_rulebook(path=DEFAULT_RULEBOOK) -> Rulebook:
    try:
        data = yaml.safe_load(Path(path).read_text(encoding="utf-8"))
    except (OSError, yaml.YAMLError) as e:
        raise RulebookError(f"Cannot read rulebook {path}: {e}") from e
    schema = json.loads((RULEBOOK_DIR / "schema.json").read_text(encoding="utf-8"))
    problems = [f"{'/'.join(map(str, e.path)) or 'top level'}: {e.message}"
                for e in jsonschema.Draft202012Validator(schema).iter_errors(data)]
    if not problems:
        ids = [r["id"] for r in data["rules"]]
        problems += [f"rule {i}: id used twice" for i in {i for i in ids if ids.count(i) > 1}]
        for r in data["rules"]:
            spec = REGISTRY.get(r["check"])
            if spec is None:
                problems.append(f"rule {r['id']}: unknown check '{r['check']}'")
                continue
            params = r.get("params", {})
            problems += [f"rule {r['id']}: unknown parameter '{k}'" for k in params if k not in spec.params]
            problems += [f"rule {r['id']}: parameter '{k}' is missing" for k in spec.params if k not in params]
            problems += [f"rule {r['id']}: parameter '{k}' has the wrong type" for k, v in params.items()
                         if k in spec.params and (not isinstance(v, spec.params[k]) or isinstance(v, bool)
                                                  and spec.params[k] is not bool)]
        for c in data["coverage"]:
            problems += [f"coverage {c['item']}: unknown rule '{i}'" for i in c["rules"] if i not in ids]
            if (c["checkable"] == "no") != (not c["rules"]):
                problems.append(f"coverage {c['item']}: rules must be listed unless checkable is 'no'")
    if problems:
        raise RulebookError(f"Rulebook {Path(path).name} is not valid:\n- " + "\n- ".join(problems))
    head = data["rulebook"]
    on, off = ([r for r in data["rules"] if r.get("enabled", True) is flag] for flag in (True, False))
    return Rulebook(head["id"], head["version"], head["status"], on, data["coverage"], off)
