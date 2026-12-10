import copy
from typing import Optional

import pytest
from ewokscore.graph.schema import LATEST_VERSION
from orangecanvas.scheme import Scheme

from ..gui.workflows import owscheme
from ..gui.workflows._requirements import add_bootstrap_distributions
from .utils import QT_BINDINGS
from .utils import assert_ows_bootstrap_distributions


@pytest.mark.parametrize(
    "requirements",
    [
        {"manager": {"name": "pip-venv"}},
        {"manager": {"name": "pip-venv"}, "bootstrap": None},
        {
            "manager": {"name": "pip-venv"},
            "bootstrap": {"distributions": {"ewoks": "7.0.0"}},
        },
    ],
)
def test_add_bootstrap_distributions(requirements: dict) -> None:
    """Only ewoksorange and one Qt binding are added. The other requirements and
    pinned distributions are kept and the input is not modified."""
    original = copy.deepcopy(requirements)

    result = add_bootstrap_distributions(requirements)

    assert_ows_bootstrap_distributions(result)
    assert requirements == original
    assert result["manager"] == original["manager"]
    pinned = (original.get("bootstrap") or {}).get("distributions", {})
    distributions = result["bootstrap"]["distributions"]
    assert pinned.items() <= distributions.items()
    assert set(distributions) - QT_BINDINGS == {"ewoksorange", *pinned}


def test_add_bootstrap_distributions_keeps_pinned() -> None:
    requirements = {"bootstrap": {"distributions": {"ewoksorange": "1.0"}}}
    result = add_bootstrap_distributions(requirements)
    assert result["bootstrap"]["distributions"]["ewoksorange"] == "1.0"


_REQUIREMENTS = {"bootstrap": {"distributions": {"ewoksorange": "1.0"}}}
_INPUT_SCHEMA = {"input_schema": {"a": {"type": "integer"}}}
_LATEST = {"schema_version": str(LATEST_VERSION)}


@pytest.mark.parametrize(
    "loaded, requirements, expected",
    [
        (None, None, None),
        (None, _REQUIREMENTS, {"requirements": _REQUIREMENTS, **_LATEST}),
        (
            {**_INPUT_SCHEMA, "requirements": ["numpy"], "schema_version": "1.3"},
            None,
            {**_INPUT_SCHEMA, "schema_version": "1.3"},
        ),
        (
            {**_INPUT_SCHEMA, "requirements": ["numpy"], "schema_version": "1.3"},
            _REQUIREMENTS,
            {**_INPUT_SCHEMA, "requirements": _REQUIREMENTS, **_LATEST},
        ),
    ],
)
def test_update_ewoks_graph_attrs(
    ewoksorange_qtapp,
    loaded: Optional[dict],
    requirements: Optional[dict],
    expected: Optional[dict],
) -> None:
    """New requirements replace the loaded ones, with the latest schema version.
    `None` removes them and keeps the loaded schema version. Other attributes are
    kept."""
    scheme = Scheme()
    scheme.set_runtime_env(owscheme._EWOKS_GRAPH_ATTRS_TAG, loaded)
    owscheme._update_ewoks_graph_attrs(scheme, requirements)
    assert scheme.get_runtime_env(owscheme._EWOKS_GRAPH_ATTRS_TAG) == expected
