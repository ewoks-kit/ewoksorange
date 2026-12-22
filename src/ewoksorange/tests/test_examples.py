import numpy
import pytest
from ewokscore import load_graph
from ewokscore.tests.examples.graphs import get_graph
from ewokscore.tests.examples.graphs import graph_names
from ewokscore.tests.test_examples import assert_convert_graph
from ewokscore.tests.utils.results import assert_execute_graph_tasks

from ..bindings import convert_graph
from ..bindings import execute_graph
from ..gui.workflows.owscheme import graph_is_supported


@pytest.mark.parametrize("graph_name", graph_names())
def test_execute_graph(graph_name, tmp_path, ewoksorange_qtapp):
    """Test graph execution like the Orange canvas would do it"""
    graph, expected = get_graph(graph_name)
    ewoksgraph = load_graph(graph)
    varinfo = {"root_uri": str(tmp_path)}
    if not graph_is_supported(ewoksgraph):
        pytest.skip("graph not supported by orange")

    execute_graph(
        ewoksgraph,
        varinfo=varinfo,
        error_on_duplicates=False,
        tmpdir=tmp_path,
        no_gui=True,
        timeout=10,
    )

    assert_execute_graph_tasks(ewoksgraph, dict(), expected, varinfo=varinfo)


@pytest.mark.parametrize("graph_name", graph_names())
def test_convert_graph(graph_name, tmp_path):
    graph, _ = get_graph(graph_name)
    ewoksgraph = load_graph(graph)
    ewoksgraph.graph.graph.pop("ows", None)
    for node_id, node_attrs in ewoksgraph.graph.nodes.items():
        node_attrs["label"] = node_id
        node_attrs.pop("ows", None)
        node_attrs.pop("uiProps", None)

    representations = [
        (
            {
                "representation": "ows",
                "title_as_node_id": True,
                "preserve_ows_info": False,
            },
            {"representation": "ows"},
            "ows",
        )
    ]
    if graph_is_supported(ewoksgraph):
        assert_convert_graph(
            convert_graph, ewoksgraph, tmp_path, representations=representations
        )
    else:
        with pytest.raises(RuntimeError):
            assert_convert_graph(
                convert_graph, ewoksgraph, tmp_path, representations=representations
            )


def test_execute_graph_with_pickled_inputs(tmp_path, ewoksorange_qtapp):
    """Node settings that need pickle do not block headless execution"""
    graph = {
        "graph": {"id": "pickled_inputs"},
        "nodes": [
            {
                "id": "sum",
                "task_type": "class",
                "task_identifier": "ewoksorange.tests.examples.tasks.SumTaskTest",
                "default_inputs": [
                    {"name": "a", "value": numpy.float64(1)},
                    {"name": "b", "value": numpy.float64(2)},
                ],
            }
        ],
    }
    result = execute_graph(
        graph, tmpdir=tmp_path, no_gui=True, outputs=[{"all": True}], timeout=10
    )
    assert result == {"result": 3}
