import contextlib
import importlib
import os
import sys
import warnings
from pathlib import Path
from typing import Any
from typing import Dict
from typing import Generator
from typing import List
from typing import Optional
from typing import Union

import ewokscore
import networkx
from ewokscore.graph import TaskGraph
from ewokscore.graph import graph_io
from ewokscore.graph.serialize import GraphRepresentation

from ..gui.canvas.handler import OrangeCanvasHandler
from ..gui.canvas.main import main as launchcanvas
from ..gui.workflows import owscheme
from ..gui.workflows.representation import get_representation
from ..gui.workflows.representation import ows_file_context


@ewokscore.execute_graph_decorator(engine="orange")
def execute_graph(
    graph: Any,
    inputs: Optional[List[dict]] = None,
    load_options: Optional[dict] = None,
    varinfo: Optional[dict] = None,
    execinfo: Optional[dict] = None,
    task_options: Optional[dict] = None,
    outputs: Optional[List[dict]] = None,
    merge_outputs: Optional[bool] = True,
    error_on_duplicates: bool = True,
    tmpdir: Optional[str] = None,
    no_gui: bool = False,
    orange_canvas_handler: Optional[OrangeCanvasHandler] = None,
    timeout: Optional[float] = None,
) -> Optional[Dict]:
    """Execute a workflow with Orange.

    :param graph: the workflow, in any format that `load_graph` accepts.
    :param inputs: input values of the workflow nodes. See
                   `ewokscore.graph.graph_io.parse_inputs`.
    :param load_options: options of `load_graph`.
    :param varinfo: data persistence configuration of the task outputs.
    :param execinfo: Ewoks event handling configuration.
    :param task_options: extra options for all tasks.
    :param outputs: task outputs to return. Requires `no_gui`. Default: return
                    `None`.
    :param merge_outputs: merge the outputs of all tasks in one dictionary. When
                          `False`, the outputs are grouped per node id.
    :param error_on_duplicates: raise an error when more than one widget exists
                                for a task. When `False`, use the first widget.
    :param tmpdir: directory for the temporary `.ows` file. Default: a temporary
                   directory with `no_gui`, else the current working directory.
    :param no_gui: execute the workflow without the Orange canvas. When `False`,
                   open the workflow in the Orange canvas.
    :param orange_canvas_handler: canvas handler that executes the workflow with
                                  `no_gui`. Default: a new handler, closed after
                                  the execution.
    :param timeout: maximum time in seconds to wait for the workflow to finish
                    with `no_gui`. Default: no limit.
    """
    if outputs and not no_gui:
        raise ValueError(
            "The Orange3 binding cannot return any results unless `no_gui=True`"
        )
    # The canvas proposes to save in the directory of the file it opens
    if tmpdir is None and not no_gui:
        tmpdir = os.getcwd()
    with ows_file_context(
        graph,
        inputs=inputs,
        load_options=load_options,
        varinfo=varinfo,
        execinfo=execinfo,
        task_options=task_options,
        error_on_duplicates=error_on_duplicates,
        tmpdir=tmpdir,
    ) as ows_filename:
        if no_gui:
            with _orange_canvas_handler(orange_canvas_handler) as handler:
                return _execute_graph_headless(
                    graph,
                    handler,
                    ows_filename,
                    inputs=inputs,
                    outputs=outputs,
                    merge_outputs=merge_outputs,
                    timeout=timeout,
                )
        else:
            argv = [sys.argv[0], ows_filename]
            launchcanvas(argv=argv)
            return None


def _execute_graph_headless(
    graph: Any,
    handler: OrangeCanvasHandler,
    ows_filename: str,
    inputs: Optional[List[dict]] = None,
    outputs: Optional[List[dict]] = None,
    merge_outputs: Optional[bool] = True,
    load_options: Optional[dict] = None,
    timeout: Optional[float] = None,
):
    exception: Optional[BaseException] = None
    try:
        handler.load_ows(ows_filename)
        handler.start_workflow()
        handler.wait_widgets(timeout=timeout)
        if outputs is None:
            return None
        taskgraph = load_graph(graph, inputs=inputs, **(load_options or dict()))
        return _get_output_values(
            handler, taskgraph.graph, outputs, merge_outputs=merge_outputs
        )
    except BaseException as e:
        exception = e
        raise
    finally:
        # Needed for the ewoks events
        try:
            handler.scheme.ewoks_finalize(exception=exception)
        except AttributeError:
            # `scheme_ewoks_events` not called yet
            pass


@contextlib.contextmanager
def _orange_canvas_handler(
    handler: Optional[OrangeCanvasHandler] = None,
) -> Generator[OrangeCanvasHandler, None, None]:
    """Yield `handler` as-is, or a fresh `OrangeCanvasHandler` (created and closed
    here) when not provided."""
    if handler is not None:
        yield handler
        return
    with OrangeCanvasHandler() as handler:
        yield handler


def _get_output_values(
    handler: OrangeCanvasHandler,
    graph,
    outputs: List[dict],
    merge_outputs: Optional[bool] = True,
) -> Dict:
    parsed_outputs = graph_io.parse_outputs(graph, outputs)
    output_node_ids = {item["id"] for item in parsed_outputs}
    output_values: Dict = dict()
    for node_id in networkx.topological_sort(graph):
        if node_id not in output_node_ids:
            # optimization: skip widget lookup
            continue
        widget = handler.widget_from_id(node_id)
        task_output_values = handler.get_task_output_values(widget)
        graph_io.add_output_values(
            output_values,
            node_id,
            task_output_values,
            parsed_outputs,
            merge_outputs=merge_outputs,
        )
    return output_values


def load_graph(
    graph: Any,
    inputs: Optional[List[dict]] = None,
    representation: Optional[Union[GraphRepresentation, str]] = None,
    root_dir: Optional[Union[str, Path]] = None,
    root_module: Optional[str] = None,
    preserve_ows_info: Optional[bool] = True,
    title_as_node_id: Optional[bool] = False,
) -> TaskGraph:
    representation = get_representation(graph, representation=representation)
    if representation == "ows":
        return owscheme.ows_to_ewoks(
            graph,
            inputs=inputs,
            root_dir=root_dir,
            root_module=root_module,
            preserve_ows_info=preserve_ows_info,
            title_as_node_id=title_as_node_id,
        )
    else:
        return ewokscore.load_graph(
            graph,
            inputs=inputs,
            representation=representation,
            root_dir=root_dir,
            root_module=root_module,
        )


def save_graph(
    graph: TaskGraph,
    destination,
    representation: Optional[Union[GraphRepresentation, str]] = None,
    **save_options,
) -> Union[str, dict]:
    representation = get_representation(destination, representation=representation)
    if representation == "ows":
        owscheme.ewoks_to_ows(graph, destination, **save_options)
        return destination
    else:
        return graph.dump(destination, representation=representation, **save_options)


def convert_graph(
    source,
    destination,
    inputs: Optional[List[dict]] = None,
    load_options: Optional[dict] = None,
    save_options: Optional[dict] = None,
) -> Union[str, dict]:
    if load_options is None:
        load_options = dict()
    if save_options is None:
        save_options = dict()
    graph = load_graph(source, inputs=inputs, **load_options)
    return save_graph(graph, destination, **save_options)


__deprecated_submodules__ = {
    "owsconvert": "ewoksorange.bindings.owsconvert",
    "owwidgets": "ewoksorange.bindings.owwidgets",
    "progress": "ewoksorange.bindings.progress",
    "taskwrapper": "ewoksorange.bindings.taskwrapper",
}


def __getattr__(name):
    for full_module in __deprecated_submodules__.values():
        try:
            submod = importlib.import_module(full_module)
            if hasattr(submod, name):
                warnings.warn(
                    f"Accessing '{name}' from '{__name__}' is deprecated. "
                    f"Please import from '{full_module}' instead.",
                    DeprecationWarning,
                    stacklevel=2,
                )
                return getattr(submod, name)
        except ImportError:
            continue

    raise AttributeError(f"module '{__name__}' has no attribute '{name}'")
