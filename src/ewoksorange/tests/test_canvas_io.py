import importlib.metadata
import io
import json

import pytest
from defusedxml.ElementTree import parse as xml_parse
from ewokscore import load_graph
from ewokscore.graph.schema import LATEST_VERSION
from orangecanvas.scheme import readwrite

from ewoksorange.gui.canvas import menu
from ewoksorange.gui.canvas.handler import OrangeCanvasHandler
from ewoksorange.gui.workflows import owscheme
from ewoksorange.gui.workflows._requirements import add_bootstrap_distributions
from ewoksorange.gui.workflows.owscheme import _read_ewoks_graph_attrs
from ewoksorange.gui.workflows.owscheme import ewoks_to_ows
from ewoksorange.gui.workflows.owscheme import ows_to_ewoks

from .utils import assert_ows_bootstrap_distributions


def test_exported_json_matches_manual_workflow(
    tmp_path, monkeypatch, ewoksorange_qtapp
):
    destination_path = tmp_path / "exported_workflow.json"
    graph = {
        "nodes": [
            {
                "id": "source",
                "task_type": "class",
                "task_identifier": "ewokscore.tests.examples.tasks.sumtask.SumTask",
            },
            {
                "id": "sink",
                "task_type": "class",
                "task_identifier": "ewokscore.tests.examples.tasks.sumtask.SumTask",
            },
        ],
        "links": [
            {
                "source": "source",
                "target": "sink",
                "data_mapping": [{"source_output": "result", "target_input": "a"}],
            }
        ],
    }

    source_path = tmp_path / "source_workflow.json"

    with open(source_path, "w") as f:
        json.dump(graph, f)

    # Here i import to the canvas then re export it and verify the exported json.

    with OrangeCanvasHandler() as handler:
        monkeypatch.setattr(
            menu.QFileDialog,
            "getOpenFileName",
            lambda *args, **kwargs: (str(source_path), ""),
        )

        menu._import_ewoks_workflow(handler.canvas)

        monkeypatch.setattr(
            menu.QFileDialog,
            "getSaveFileName",
            lambda *_args, **_kwargs: (str(destination_path), ""),
        )
        menu._export_ewoks_workflow(handler.canvas)

        with open(destination_path) as f:
            exported_workflow = json.load(f)

        assert exported_workflow["nodes"][0]["id"] == "source"
        assert exported_workflow["nodes"][1]["id"] == "sink"
        assert exported_workflow["links"] == graph["links"]


_INPUT_SCHEMA = {"a": {"type": "integer"}}

# Requirements that cannot come from the current environment
_LOADED_REQUIREMENTS = {
    "manager": {"name": "fake-manager", "version": "0.0.1"},
    "bootstrap": {
        "distributions": {"fake-distribution": "0.0.1", "ewoksorange": "0.0.1"}
    },
}

_GRAPH = {
    "graph": {
        "id": "workflow",
        "requirements": _LOADED_REQUIREMENTS,
        "input_schema": _INPUT_SCHEMA,
    },
    "nodes": [
        {
            "id": "sum",
            "task_type": "class",
            "task_identifier": "ewokscore.tests.examples.tasks.sumtask.SumTask",
        }
    ],
}


def _ows_file(filename: str, schema_version: str) -> str:
    """`.ows` file of `_GRAPH` with this `schema_version`."""
    ewoks_to_ows(_GRAPH, filename)
    tree = xml_parse(filename)
    elem = tree.getroot().find(owscheme._EWOKS_GRAPH_ATTRS_TAG)
    attrs = {**json.loads(elem.text), "schema_version": schema_version}
    elem.text = json.dumps(attrs)
    tree.write(filename, encoding="utf-8", xml_declaration=True)
    return filename


@pytest.mark.parametrize("opened", ["new", "load_graph", "load_ows_v1.3"])
def test_canvas_save(orange_canvas_handler, tmp_path, opened: str) -> None:
    """File > Save of a new workflow, of an ewoks graph and of an `.ows` with an
    older schema version: the requirements of the current environment replace the
    loaded ones and follow the latest schema. The other graph attributes are
    kept."""
    if opened == "load_graph":
        orange_canvas_handler.load_graph(_GRAPH)
    elif opened == "load_ows_v1.3":
        orange_canvas_handler.load_ows(_ows_file(str(tmp_path / "loaded.ows"), "1.3"))
        loaded = orange_canvas_handler.scheme.get_runtime_env(
            owscheme._EWOKS_GRAPH_ATTRS_TAG
        )
        assert loaded["schema_version"] == "1.3"

    filename = str(tmp_path / "saved.ows")
    assert orange_canvas_handler.canvas.save_scheme_to(
        orange_canvas_handler.scheme, filename
    )

    graph_attrs = ows_to_ewoks(filename).graph.graph
    requirements = graph_attrs["requirements"]
    assert requirements == _read_ewoks_graph_attrs(filename)["requirements"]
    assert_ows_bootstrap_distributions(requirements)
    distributions = requirements["bootstrap"]["distributions"]
    assert requirements["manager"]["name"] != "fake-manager"
    assert "fake-distribution" not in distributions
    assert distributions["ewoksorange"] == importlib.metadata.version("ewoksorange")
    assert graph_attrs["schema_version"] == str(LATEST_VERSION)
    if opened != "new":
        assert graph_attrs["input_schema"] == _INPUT_SCHEMA


@pytest.mark.parametrize(
    "writer",
    [
        "scheme_to_ows_stream",
        pytest.param(
            "safe_scheme_to_ows_stream",
            marks=pytest.mark.skipif(
                not owscheme._SERIALIZE_WITH_INTERM,
                reason="requires orange-canvas-core>=0.2.11",
            ),
        ),
    ],
)
def test_canvas_serialize_graph_attrs(orange_canvas_handler, writer: str) -> None:
    """All `orangecanvas` writers save the ewoks graph attributes exactly once."""
    orange_canvas_handler.load_graph(_GRAPH)
    scheme = orange_canvas_handler.scheme
    stream = io.BytesIO()
    getattr(readwrite, writer)(scheme, stream)
    stream.seek(0)

    elems = xml_parse(stream).getroot().findall(owscheme._EWOKS_GRAPH_ATTRS_TAG)
    assert len(elems) == 1
    assert json.loads(elems[0].text) == scheme.get_runtime_env(
        owscheme._EWOKS_GRAPH_ATTRS_TAG
    )


def test_canvas_export(orange_canvas_handler, tmp_path) -> None:
    """File > Export Ewoks workflow: the exported workflow gets generated
    requirements, the open document keeps the loaded ones."""
    orange_canvas_handler.load_graph(_GRAPH)

    filename = str(tmp_path / "exported.json")
    menu._export_ewoks_workflow_to(orange_canvas_handler.canvas, filename)

    graph_attrs = load_graph(filename).graph.graph
    assert_ows_bootstrap_distributions(graph_attrs["requirements"])
    assert graph_attrs["input_schema"] == _INPUT_SCHEMA
    loaded = orange_canvas_handler.scheme.get_runtime_env(
        owscheme._EWOKS_GRAPH_ATTRS_TAG
    )
    # Loading adds the bootstrap distributions, like Import
    assert loaded["requirements"] == add_bootstrap_distributions(_LOADED_REQUIREMENTS)
