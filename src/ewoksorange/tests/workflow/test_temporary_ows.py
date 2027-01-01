import tempfile
from pathlib import Path

import pytest
from ewokscore.tests.examples.graphs import get_graph

from ...gui.workflows.owscheme import ewoks_to_ows
from ...gui.workflows.representation import ows_file_context


@pytest.mark.parametrize("representation", ["ows", None])
def test_temporary_ows_file(tmp_path, representation):
    graph, _ = get_graph("acyclic1")
    kwargs = {}
    if representation == "ows":
        graph_filename = str(tmp_path / "workflow.ows")
        ewoks_to_ows(graph, graph_filename, error_on_duplicates=False)
        graph = graph_filename
        # Without anything to add, the file itself is used
        kwargs["varinfo"] = {"root_uri": str(tmp_path)}

    with ows_file_context(graph, error_on_duplicates=False, **kwargs) as filename:
        temporary = Path(filename)
        assert temporary.exists()
        assert temporary.parent.parent == Path(tempfile.gettempdir())

    assert not temporary.parent.exists()
