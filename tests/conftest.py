import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).parent))


@pytest.fixture(scope="session")
def every_rule(tmp_path_factory):
    """The rulebook with the switched-off rules on, so that their checks stay tested."""
    from reportcheck.rules import DEFAULT_RULEBOOK

    lines = DEFAULT_RULEBOOK.read_text(encoding="utf-8").splitlines(keepends=True)
    path = tmp_path_factory.mktemp("rulebook") / "every-rule.yaml"
    path.write_text("".join(x for x in lines if not x.strip().startswith("enabled: false")), encoding="utf-8")
    return path


@pytest.fixture(scope="session")
def fixtures(tmp_path_factory):
    from build_fixtures import build

    out, made = tmp_path_factory.mktemp("reports"), {}

    def get(name="clean", **kwargs):
        if name not in made:
            made[name] = build(out, name, **kwargs)
        return made[name]

    return get
