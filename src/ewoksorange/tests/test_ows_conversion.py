import json
from collections import namedtuple
from typing import Optional

try:
    from importlib.resources import files as resource_files
except ImportError:
    from importlib_resources import files as resource_files

import pytest
from defusedxml.ElementTree import parse as xml_parse
from ewokscore import load_graph
from ewokscore.graph.schema import LATEST_VERSION
from ewokscore.tests.examples.graphs import get_graph
from ewokscore.tests.examples.graphs import graph_names
from orangecanvas.scheme import Scheme

from ..gui.canvas import menu
from ..gui.owwidgets.base import OWWidget
from ..gui.workflows import owscheme
from ..gui.workflows._requirements import _qt_binding_distribution
from ..gui.workflows._requirements import add_qt_binding_to_bootstrap
from ..gui.workflows.owscheme import _native_widget_project_name
from ..gui.workflows.owscheme import _read_ewoks_graph_attrs
from ..gui.workflows.owscheme import ewoks_to_ows
from ..gui.workflows.owscheme import graph_is_supported
from ..gui.workflows.owscheme import ows_to_ewoks
from ..gui.workflows.owscheme import read_ows
from ..gui.workflows.task_wrappers import OWWIDGET_TASKS_GENERATOR

_FakeEntryPoint = namedtuple("_FakeEntryPoint", ["target", "dist"])


def _make_widget_class(module_name, category="Unknown", name="OWFake"):
    widget_class = type(name, (), {"category": category})
    widget_class.__module__ = module_name
    return widget_class


@pytest.fixture
def patch_pkg_meta(monkeypatch):
    """Patch the entry-point lookup used by `_native_widget_project_name`.

    `entry_points` is set up so `get_entry_point_module_name`/`get_distribution_name`
    just return the fake entry point's fields directly, decoupling the test
    from the real importlib.metadata/pkg_resources objects.
    """

    def _patch(entry_points):
        monkeypatch.setattr(
            owscheme.pkg_meta, "entry_points", lambda group: entry_points
        )
        monkeypatch.setattr(
            owscheme.pkg_meta, "get_entry_point_module_name", lambda ep: ep.target
        )
        monkeypatch.setattr(
            owscheme.pkg_meta, "get_distribution_name", lambda dist: dist
        )

    return _patch


def test_native_widget_project_name_exact_module_match(patch_pkg_meta):
    """test '_native_widget_project_name' with a widget module that exactly matches a registered entry point"""
    patch_pkg_meta([_FakeEntryPoint("orangecontrib.ewoksdemo", "ewoksorange")])
    widget_class = _make_widget_class("orangecontrib.ewoksdemo")

    assert _native_widget_project_name(widget_class) == "ewoksorange"


def test_native_widget_project_name_longest_match_wins(patch_pkg_meta):
    """When several registered entry points are prefixes of the widget's module,
    the most specific (longest) one is the actual owning distribution."""
    entry_points = [
        _FakeEntryPoint("orangecontrib.foo", "distro_a"),
        _FakeEntryPoint("orangecontrib.foo.bar", "distro_b"),
    ]
    widget_class = _make_widget_class("orangecontrib.foo.bar.owwidget")

    patch_pkg_meta(entry_points)
    assert _native_widget_project_name(widget_class) == "distro_b"


def test_native_widget_project_name_falls_back_to_dynamic_registration(
    patch_pkg_meta, monkeypatch
):
    """test '_native_widget_project_name'  and dynamic project names"""
    patch_pkg_meta([])
    monkeypatch.setattr(
        owscheme, "get_dynamic_widget_project_name", lambda qualname: "dynamic_distro"
    )
    widget_class = _make_widget_class("some.random.module")

    assert _native_widget_project_name(widget_class) == "dynamic_distro"


def test_ows_to_ewoks_sumtask_tutorial(tmp_path, ewoksorange_qtapp):
    """Test conversion of orange worflow files to ewoks and back"""
    from orangecontrib.ewokstest import tutorials

    filename = resource_files(tutorials).joinpath("sumtask_tutorial.ows")
    ewoksgraph = ows_to_ewoks(str(filename))

    destination = str(tmp_path / "ewoksgraph.ows")
    ewoks_to_ows(ewoksgraph, destination, error_on_duplicates=False)
    ewoksgraph2 = ows_to_ewoks(destination)
    assert ewoksgraph == ewoksgraph2


def test_ows_to_ewoks_sumlist_tutorial(tmp_path, ewoksorange_qtapp):
    """Test conversion of orange worflow files to ewoks and back"""
    from orangecontrib.ewokstest import tutorials

    filename = resource_files(tutorials).joinpath("sumlist_tutorial.ows")
    ewoksgraph = ows_to_ewoks(str(filename))

    destination = str(tmp_path / "ewoksgraph.ows")
    ewoks_to_ows(ewoksgraph, destination)
    ewoksgraph2 = ows_to_ewoks(destination)
    assert ewoksgraph == ewoksgraph2


@pytest.mark.parametrize("graph_name", graph_names())
def test_ewoks_to_ows(graph_name, tmp_path):
    """Test conversion of ewoks to orange worflow files and back"""
    graph, _ = get_graph(graph_name)
    ewoksgraph = load_graph(graph)
    ewoksgraph.graph.graph.pop("ows", None)
    for node_id, node_attrs in ewoksgraph.graph.nodes.items():
        node_attrs["label"] = node_id
        node_attrs.pop("ows", None)
        node_attrs.pop("uiProps", None)

    destination = str(tmp_path / "ewoksgraph2.ows")
    if not graph_is_supported(ewoksgraph):
        with pytest.raises(RuntimeError):
            ewoks_to_ows(ewoksgraph, destination)
        return

    ewoks_to_ows(ewoksgraph, destination, error_on_duplicates=False)
    ewoksgraph2 = ows_to_ewoks(
        destination, title_as_node_id=True, preserve_ows_info=False
    )
    assert ewoksgraph == ewoksgraph2


class _NativeWidgetWithoutInstances(OWWidget):
    name = "no instances"

    def __init__(self, *args, **kwargs):
        raise RuntimeError("conversion must not instantiate the widget")


def test_ewoks_to_ows_native_widget(tmp_path):
    graph = {
        "graph": {"id": "native"},
        "nodes": [
            {
                "id": "native",
                "task_type": "generated",
                "task_identifier": f"{__name__}._NativeWidgetWithoutInstances",
                "task_generator": OWWIDGET_TASKS_GENERATOR,
            }
        ],
    }
    ewoks_to_ows(graph, str(tmp_path / "native.ows"))


def test_read_ewoks_graph_attrs_from_path_and_stream(tmp_path):
    content = (
        b'<?xml version="1.0" ?>'
        b"<scheme>"
        b'<ewoks_graph_attrs>{"foo": "bar"}</ewoks_graph_attrs>'
        b"</scheme>"
    )
    filename = tmp_path / "test.ows"
    filename.write_bytes(content)

    assert _read_ewoks_graph_attrs(str(filename)) == {"foo": "bar"}

    with open(filename, "rb") as stream:
        assert _read_ewoks_graph_attrs(stream) == {"foo": "bar"}
        assert stream.tell() == 0  # stream position must be preserved


def test_read_ewoks_graph_attrs_restores_stream_position_on_failure(tmp_path):
    filename = tmp_path / "invalid.ows"
    filename.write_bytes(b"not xml")

    assert _read_ewoks_graph_attrs(str(filename)) is None

    with open(filename, "rb") as stream:
        assert _read_ewoks_graph_attrs(stream) is None
        assert stream.tell() == 0


_GRAPH_WITH_ATTRS = {
    "graph": {
        "id": "graph_with_attrs",
        "label": "Graph with attributes",
        "requirements": ["numpy"],
        "input_schema": {"a": {"type": "integer"}},
    },
    "nodes": [
        {
            "id": "sum",
            "task_type": "class",
            "task_identifier": "ewokscore.tests.examples.tasks.sumtask.SumTask",
            "default_inputs": [{"name": "a", "value": 1}],
        }
    ],
    "links": [],
}

_EXTRA_GRAPH_ATTRS = {
    "requirements": ["numpy"],
    "input_schema": {"a": {"type": "integer"}},
}


def _assert_extra_graph_attrs(graph_attrs: dict):
    for key, value in _EXTRA_GRAPH_ATTRS.items():
        assert graph_attrs.get(key) == value, key


@pytest.mark.parametrize("from_stream", [False, True])
def test_ows_to_ewoks_keeps_graph_attrs(tmp_path, from_stream):
    filename = str(tmp_path / "workflow.ows")
    ewoks_to_ows(_GRAPH_WITH_ATTRS, filename)

    if from_stream:
        with open(filename, "rb") as stream:
            ewoksgraph = ows_to_ewoks(stream)
            assert stream.tell() == 0  # stream position must be preserved
    else:
        ewoksgraph = ows_to_ewoks(filename)

    _assert_extra_graph_attrs(ewoksgraph.graph.graph)


def _assert_input_schema(graph_attrs: dict) -> None:
    """The requirements can be generated: only assert on the other attributes."""
    assert graph_attrs["input_schema"] == _EXTRA_GRAPH_ATTRS["input_schema"]


def _assert_generated_requirements(graph_attrs: dict) -> None:
    assert "ewoksorange" in graph_attrs["requirements"]["bootstrap"]["distributions"]


def test_canvas_save_and_export_keep_graph_attrs(orange_canvas_handler, tmp_path):
    orange_canvas_handler.load_graph(_GRAPH_WITH_ATTRS)
    scheme = orange_canvas_handler.scheme

    # "File > Save"
    filename = str(tmp_path / "saved.ows")
    assert orange_canvas_handler.canvas.save_scheme_to(scheme, filename)
    _assert_input_schema(_read_ewoks_graph_attrs(filename))
    _assert_input_schema(ows_to_ewoks(filename).graph.graph)

    # "File > Export Ewoks workflow..."
    filename = str(tmp_path / "exported.json")
    menu._export_ewoks_workflow_to(orange_canvas_handler.canvas, filename)
    _assert_input_schema(load_graph(filename).graph.graph)


def test_read_ows_and_graph_attrs_do_not_consume_stream(tmp_path):
    filename = str(tmp_path / "workflow.ows")
    ewoks_to_ows(_GRAPH_WITH_ATTRS, filename)

    with open(filename, "rb") as stream:
        ows = read_ows(stream)
        assert stream.tell() == 0
        # Call order does not matter: the stream is still fully readable
        _assert_extra_graph_attrs(_read_ewoks_graph_attrs(stream))
        assert stream.tell() == 0
        assert read_ows(stream).title == ows.title
        assert stream.tell() == 0


def test_canvas_save_generates_requirements(orange_canvas_handler, tmp_path) -> None:
    orange_canvas_handler.load_graph(_GRAPH_WITH_ATTRS)
    filename = str(tmp_path / "saved.ows")
    assert orange_canvas_handler.canvas.save_scheme_to(
        orange_canvas_handler.scheme, filename
    )

    graph_attrs = _read_ewoks_graph_attrs(filename)
    _assert_generated_requirements(graph_attrs)
    _assert_input_schema(graph_attrs)
    assert (
        ows_to_ewoks(filename).graph.graph["requirements"]
        == graph_attrs["requirements"]
    )


def _ows_with_schema_version(filename: str, schema_version: str) -> str:
    """An `.ows` file whose ewoks graph attributes have this `schema_version`."""
    ewoks_to_ows(_GRAPH_WITH_ATTRS, filename)
    tree = xml_parse(filename)
    elem = tree.getroot().find(owscheme._EWOKS_GRAPH_ATTRS_TAG)
    elem.text = json.dumps({**json.loads(elem.text), "schema_version": schema_version})
    tree.write(filename, encoding="utf-8", xml_declaration=True)
    return filename


@pytest.mark.parametrize("loaded_schema_version", [None, "1.3"])
def test_canvas_save_writes_latest_schema_version(
    orange_canvas_handler, tmp_path, loaded_schema_version: Optional[str]
) -> None:
    """The generated requirements follow the latest schema, for a new workflow
    and for a workflow loaded with an older schema version."""
    if loaded_schema_version:
        orange_canvas_handler.load_ows(
            _ows_with_schema_version(
                str(tmp_path / "loaded.ows"), loaded_schema_version
            )
        )
        loaded_attrs = orange_canvas_handler.scheme.get_runtime_env(
            owscheme._EWOKS_GRAPH_ATTRS_TAG
        )
        assert loaded_attrs["schema_version"] == loaded_schema_version

    filename = str(tmp_path / "saved.ows")
    assert orange_canvas_handler.canvas.save_scheme_to(
        orange_canvas_handler.scheme, filename
    )

    graph_attrs = _read_ewoks_graph_attrs(filename)
    _assert_generated_requirements(graph_attrs)
    _assert_qt_binding_in_bootstrap(graph_attrs)
    assert graph_attrs["schema_version"] == str(LATEST_VERSION)


def test_canvas_export_generates_requirements(orange_canvas_handler, tmp_path) -> None:
    filename = str(tmp_path / "exported.json")
    orange_canvas_handler.load_graph(_GRAPH_WITH_ATTRS)
    menu._export_ewoks_workflow_to(orange_canvas_handler.canvas, filename)

    graph_attrs = load_graph(filename).graph.graph
    _assert_generated_requirements(graph_attrs)
    # Loading a JSON workflow does not need Qt
    assert _QT_NAME not in graph_attrs["requirements"]["bootstrap"]["distributions"]
    _assert_input_schema(graph_attrs)
    # The open document keeps the requirements it was loaded with
    scheme = orange_canvas_handler.scheme
    _assert_extra_graph_attrs(scheme.get_runtime_env(owscheme._EWOKS_GRAPH_ATTRS_TAG))


_REQUIREMENTS = {"bootstrap": {"distributions": {"ewoksorange": "1.0"}}}
_QT_NAME, _QT_VERSION = _qt_binding_distribution()
_SAVED_REQUIREMENTS = {
    "bootstrap": {"distributions": {"ewoksorange": "1.0", _QT_NAME: _QT_VERSION}}
}
_LATEST = {"schema_version": str(LATEST_VERSION)}


def _assert_qt_binding_in_bootstrap(graph_attrs: dict) -> None:
    distributions = graph_attrs["requirements"]["bootstrap"]["distributions"]
    assert distributions[_QT_NAME] == _QT_VERSION


@pytest.mark.parametrize(
    "loaded, requirements, expected",
    [
        (None, None, None),
        (None, _REQUIREMENTS, {"requirements": _SAVED_REQUIREMENTS, **_LATEST}),
        (
            _EXTRA_GRAPH_ATTRS,
            None,
            {"input_schema": _EXTRA_GRAPH_ATTRS["input_schema"]},
        ),
        (
            _EXTRA_GRAPH_ATTRS,
            _REQUIREMENTS,
            {**_EXTRA_GRAPH_ATTRS, "requirements": _SAVED_REQUIREMENTS, **_LATEST},
        ),
        (
            {**_EXTRA_GRAPH_ATTRS, "schema_version": "1.3"},
            None,
            {
                "input_schema": _EXTRA_GRAPH_ATTRS["input_schema"],
                "schema_version": "1.3",
            },
        ),
        (
            {**_EXTRA_GRAPH_ATTRS, "schema_version": "1.3"},
            _REQUIREMENTS,
            {**_EXTRA_GRAPH_ATTRS, "requirements": _SAVED_REQUIREMENTS, **_LATEST},
        ),
    ],
)
def test_update_ewoks_graph_attrs(
    ewoksorange_qtapp,
    loaded: Optional[dict],
    requirements: Optional[dict],
    expected: Optional[dict],
) -> None:
    """New requirements replace the loaded ones, with the latest schema version
    and the Qt binding in their bootstrap distributions. `None` removes them and
    keeps the loaded schema version."""
    scheme = Scheme()
    scheme.set_runtime_env(owscheme._EWOKS_GRAPH_ATTRS_TAG, loaded)
    owscheme._update_ewoks_graph_attrs(scheme, requirements)
    assert scheme.get_runtime_env(owscheme._EWOKS_GRAPH_ATTRS_TAG) == expected


@pytest.mark.parametrize(
    "requirements",
    [
        ["numpy"],
        {"manager": {"name": "pip-venv"}},
        {"bootstrap": None},
        {"bootstrap": {"distributions": {}}},
    ],
)
def test_add_qt_binding_to_bootstrap_without_bootstrap(requirements) -> None:
    assert add_qt_binding_to_bootstrap(requirements) is requirements


def test_add_qt_binding_to_bootstrap() -> None:
    requirements = {"bootstrap": {"distributions": {"ewoksorange": "1.0"}}}
    assert add_qt_binding_to_bootstrap(requirements) == _SAVED_REQUIREMENTS
    # The original requirements are not modified
    assert requirements == {"bootstrap": {"distributions": {"ewoksorange": "1.0"}}}

    # A pinned Qt binding is kept
    requirements = {"bootstrap": {"distributions": {_QT_NAME: "0.1"}}}
    assert add_qt_binding_to_bootstrap(requirements) is requirements


def test_ewoks_to_ows_adds_qt_binding_to_bootstrap(tmp_path) -> None:
    """Loading the `.ows` workflow in the bootstrap environment requires Qt."""
    graph = load_graph(
        {
            **_GRAPH_WITH_ATTRS,
            "graph": {**_GRAPH_WITH_ATTRS["graph"], "requirements": _REQUIREMENTS},
        }
    )
    filename = str(tmp_path / "workflow.ows")
    ewoks_to_ows(graph, filename)

    graph_attrs = _read_ewoks_graph_attrs(filename)
    assert graph_attrs["requirements"] == _SAVED_REQUIREMENTS
    # The saved graph is not modified
    assert graph.graph.graph["requirements"] == _REQUIREMENTS
