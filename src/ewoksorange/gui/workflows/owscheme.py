import importlib.metadata
import io
import json
import logging
import os
import sys
from collections import namedtuple
from contextlib import contextmanager
from functools import partial
from pathlib import Path
from typing import IO
from typing import Callable
from typing import Iterator
from typing import List
from typing import NamedTuple
from typing import Optional
from typing import Tuple
from typing import Type
from typing import Union
from uuid import uuid4
from xml.etree import ElementTree

from defusedxml.ElementTree import parse as xml_parse
from ewokscore import load_graph
from ewokscore.graph import TaskGraph
from ewokscore.graph.schema import LATEST_VERSION
from ewokscore.graph.serialize import GraphRepresentation
from ewokscore.inittask import task_executable_info
from ewokscore.node import get_node_label
from ewokscore.task import Task
from ewoksutils.import_utils import import_qualname
from ewoksutils.import_utils import qualname
from orangecanvas.scheme import Scheme
from orangecanvas.scheme import annotations
from orangecanvas.scheme import readwrite
from packaging.version import Version

from ... import pkg_meta
from ...orange_version import ORANGE_VERSION
from ..orange_utils._signals import signal_ewoks_to_orange_name
from ..orange_utils._signals import signal_orange_to_ewoks_name
from ..orange_utils.orange_imports import OWBaseWidget
from ..owwidgets.registration import WIDGETS_ENTRY
from ..owwidgets.registration import get_dynamic_widget_project_name
from ..owwidgets.registration import get_owwidget_descriptions
from ..owwidgets.types import is_ewoks_widget_class
from ..utils import invalid_data
from ._requirements import add_bootstrap_distributions
from .task_wrappers import OWWIDGET_TASKS_GENERATOR

if sys.version_info >= (3, 10):
    from importlib.metadata import packages_distributions
else:
    # `importlib.metadata.packages_distributions` was added in Python 3.10.
    from importlib_metadata import packages_distributions

ReadSchemeType = readwrite._scheme
_original_parse_ows_stream = readwrite.parse_ows_stream
logger = logging.getLogger(__name__)

#: Modules that expose the `orangecanvas.scheme.readwrite` API to be patched.
_READWRITE_MODULES = [readwrite]

_HAS_SCHEME_TO_ETREE_2_0 = Version(
    importlib.metadata.version("orange-canvas-core")
) >= Version("0.2.11")

if ORANGE_VERSION == ORANGE_VERSION.latest_oasys:
    # OASYS2 re-implements `scheme_load` (to migrate OASYS1 workflows) with its
    # own reference to `parse_ows_stream`. Its canvas calls that implementation
    # instead of the `orangecanvas` one.
    from oasys2.canvas.scheme import readwrite as oasys_readwrite

    _READWRITE_MODULES.append(oasys_readwrite)


def widget_to_task(
    widget_qualname: str, task_qualname: str
) -> Tuple[Optional[OWBaseWidget], dict, Optional[Task]]:
    try:
        widget_class = import_qualname(widget_qualname)
    except ImportError:
        if task_qualname:
            try:
                widget_class, _ = task_to_widget(task_qualname)
            except ImportError:
                widget_class = None

    if not widget_class:
        logger.warning("Cannot import Orange widget %r", widget_qualname)

    if hasattr(widget_class, "ewokstaskclass"):
        # Ewoks Orange widget
        node_attrs = {
            "task_type": "class",
            "task_identifier": widget_class.ewokstaskclass.class_registry_name(),
        }
        ewokstaskclass = widget_class.ewokstaskclass
    else:
        # Native Orange widget
        node_attrs = {
            "task_type": "generated",
            "task_identifier": widget_qualname,
            "task_generator": OWWIDGET_TASKS_GENERATOR,
        }
        ewokstaskclass = None
    return widget_class, node_attrs, ewokstaskclass


def _native_widget_project_name(widget_class: Type[OWBaseWidget]) -> str:
    """The pip distribution name that owns a native (non-ewoks) Orange widget.

    Must be a real distribution name (e.g. "Orange3"): Orange's
    `check_requires` validates `.ows` nodes against installed distributions
    using this exact field (see
    `orangecanvas.application.canvasmain.scheme_requires`).
    """
    # Longest matching `WIDGETS_ENTRY` entry point gives the owning
    # distribution. A plain top-level-package lookup can't do this: add-ons
    # share the `orangecontrib` namespace package, so they'd all resolve to
    # the same ambiguous set of distributions.
    module_name = widget_class.__module__
    project_name = None
    best_match_length = -1
    for entry_point in pkg_meta.entry_points(WIDGETS_ENTRY):
        target = pkg_meta.get_entry_point_module_name(entry_point)
        if module_name == target or module_name.startswith(f"{target}."):
            if len(target) > best_match_length:
                best_match_length = len(target)
                project_name = pkg_meta.get_distribution_name(entry_point.dist)
    if project_name:
        return project_name

    # No entry point: widget registered dynamically via `register_owwidget`,
    # which is told the real project name at registration time.
    project_name = get_dynamic_widget_project_name(qualname(widget_class))
    if project_name:
        return project_name

    # Registered neither way (e.g. a native widget used in a test before
    # `register_owwidget` runs for it): guess from the top-level package.
    # Ambiguous for `orangecontrib`-rooted add-ons (see above), but still a
    # real distribution name, unlike `widget_class.category` below.
    top_level_package = module_name.split(".", 1)[0]
    distributions = packages_distributions().get(top_level_package)
    if distributions:
        return distributions[0]

    # Last resort.
    return widget_class.category


def task_to_widgets(task_qualname: str) -> Iterator[Tuple[OWBaseWidget, str]]:
    """The `task_qualname` could be an ewoks task or an orange widget"""
    for class_desc in get_owwidget_descriptions():
        widget_class = import_qualname(class_desc.qualified_name)
        if hasattr(widget_class, "ewokstaskclass"):
            regname = widget_class.ewokstaskclass.class_registry_name()
            if regname.endswith(task_qualname):
                yield widget_class, class_desc.project_name
        elif class_desc.qualified_name == task_qualname:
            yield widget_class, class_desc.project_name


def task_to_widget(
    task_qualname: str, error_on_duplicates: bool = True
) -> Tuple[OWBaseWidget, str]:
    """The `task_qualname` could be an ewoks task or an orange widget"""
    all_widgets = list(task_to_widgets(task_qualname))
    if not all_widgets:
        from orangecontrib.ewoksnowidget import default_owwidget_class

        return default_owwidget_class(import_qualname(task_qualname))
    if len(all_widgets) == 1 or not error_on_duplicates:
        return all_widgets[0]
    raise RuntimeError("More than one widget for task " + task_qualname, all_widgets)


def node_data_to_properties(data) -> dict:
    if data is None:
        return dict()
    return readwrite.loads(data.data, data.format)


def node_data_to_default_inputs(
    data, widget_class: Type[OWBaseWidget], ewokstaskclass: Optional[Type[Task]]
) -> List[dict]:
    node_properties = node_data_to_properties(data)
    if is_ewoks_widget_class(widget_class):
        default_inputs = node_properties.get("_ewoks_default_inputs", dict())
    elif "_ewoks_default_inputs" in node_properties:
        default_inputs = node_properties["_ewoks_default_inputs"]
    else:
        if ewokstaskclass:
            default_inputs = {
                name: value
                for name, value in node_properties.items()
                if name in ewokstaskclass.input_names()
            }
        else:
            default_inputs = node_properties
    return [
        {"name": name, "value": value}
        for name, value in default_inputs.items()
        if not invalid_data.is_invalid_data(value)
    ]


def ows_to_ewoks(
    source: Union[str, IO],
    preserve_ows_info: Optional[bool] = True,
    title_as_node_id: Optional[bool] = False,
    inputs: Optional[List[dict]] = None,
    root_dir: Optional[Union[str, Path]] = None,
    root_module: Optional[str] = None,
) -> TaskGraph:
    """Load an Orange Workflow Scheme from a file or stream and convert it to a `TaskGraph`."""
    ows = read_ows(source)
    ewoksinfo = _read_ewoks_graph_attrs(source)

    description = ows.description

    if ewoksinfo is None:
        # backward compatibility: extra attrs were stored as JSON in the description
        try:
            ewoksinfo = json.loads(description)
        except Exception:
            ewoksinfo = {}
        if isinstance(ewoksinfo, dict):
            description = ewoksinfo.pop("description", description)
        else:
            ewoksinfo = {}

    if not description and isinstance(source, str):
        description = (
            "Ewoks workflow '%s'" % os.path.splitext(os.path.basename(source))[0]
        )
    if not description:
        description = "Ewoks workflow"

    title = ows.title
    if not title and isinstance(source, str):
        title = os.path.splitext(os.path.basename(source))[0]
    if not title:
        title = str(uuid4())

    nodes = list()
    widget_classes = dict()
    if title_as_node_id:
        id_to_node_id = {ows_node.id: ows_node.title for ows_node in ows.nodes}
    else:
        # Recover the original ewoks node id stored by `ewoks_to_ows`, since
        # Orange's own node id (`ows_node.id`) is just a positional index.
        id_to_node_id = dict()
        for ows_node in ows.nodes:
            ewoks_node_id = node_data_to_properties(ows_node.data).get("_ewoks_node_id")
            if ewoks_node_id is not None:
                id_to_node_id[ows_node.id] = ewoks_node_id
    if len(set(id_to_node_id.values())) != len(id_to_node_id):
        id_to_node_id = dict()

    for ows_node in ows.nodes:
        widget_class, node_attrs, ewokstaskclass = widget_to_task(
            ows_node.qualified_name, ows_node.name
        )
        owsinfo = {
            "title": ows_node.title,
            "name": ows_node.name,
            "position": str(ows_node.position),
            "version": ows_node.version,  # widget version
        }
        node_attrs["id"] = id_to_node_id.get(ows_node.id, ows_node.id)
        node_attrs["label"] = ows_node.title
        if preserve_ows_info:
            node_attrs["ows"] = owsinfo
        default_inputs = node_data_to_default_inputs(
            ows_node.data, widget_class, ewokstaskclass
        )
        if default_inputs:
            node_attrs["default_inputs"] = default_inputs
        widget_classes[ows_node.id] = widget_class
        nodes.append(node_attrs)

    links = list()
    for ows_link in ows.links:
        widget_class = widget_classes[ows_link.source_node_id]
        if widget_class is None:
            source_name = ows_link.source_channel
        else:
            source_name = signal_orange_to_ewoks_name(
                widget_class, "outputs", ows_link.source_channel
            )

        widget_class = widget_classes[ows_link.sink_node_id]
        if widget_class is None:
            sink_name = ows_link.sink_channel
        else:
            sink_name = signal_orange_to_ewoks_name(
                widget_class, "inputs", ows_link.sink_channel
            )

        link = {
            "source": id_to_node_id.get(
                ows_link.source_node_id, ows_link.source_node_id
            ),
            "target": id_to_node_id.get(ows_link.sink_node_id, ows_link.sink_node_id),
            "data_mapping": [{"source_output": source_name, "target_input": sink_name}],
        }
        links.append(link)

    links += ewoksinfo.get("missing_links", list())

    graph_attrs = dict()
    graph_attrs["id"] = title
    graph_attrs["label"] = description
    graph_attrs.update(ewoksinfo)
    if ows.annotations:
        graph_attrs["ows"] = {
            "annotations": [
                _serialize_annotation(annotation) for annotation in ows.annotations
            ]
        }

    graph = {
        "graph": graph_attrs,
        "links": links,
        "nodes": nodes,
    }

    return load_graph(graph, inputs=inputs, root_dir=root_dir, root_module=root_module)


def graph_is_supported(graph: TaskGraph) -> bool:
    all_explicit_datamapping = all(
        link_attrs.get("data_mapping") for link_attrs in graph.graph.edges.values()
    )
    return (
        not graph.is_cyclic
        and not graph.has_conditional_links
        and all_explicit_datamapping
    )


def ewoks_to_ows(
    graph,
    destination: Union[str, IO],
    varinfo: Optional[dict] = None,
    execinfo: Optional[dict] = None,
    task_options: Optional[dict] = None,
    error_on_duplicates: bool = True,
    inputs: Optional[List[dict]] = None,
    representation: Optional[Union[GraphRepresentation, str]] = None,
    root_dir: Optional[Union[str, Path]] = None,
    root_module: Optional[str] = None,
):
    """Save an ewoks graph as an Orange Workflow Scheme file. The ewoks node id's
    are lost because Orange uses node index numbers as id's.
    """
    ewoksgraph = load_graph(
        graph,
        inputs=inputs,
        representation=representation,
        root_dir=root_dir,
        root_module=root_module,
    )
    if ewoksgraph.is_cyclic:
        raise RuntimeError("Orange can only handle DAGs")
    if ewoksgraph.has_conditional_links:
        raise RuntimeError("Orange cannot handle conditional links")
    if not all(
        link_attrs.get("data_mapping") for link_attrs in ewoksgraph.graph.edges.values()
    ):
        raise RuntimeError("Orange cannot handle links without explicit data mapping")
    owsgraph = OwsSchemeWrapper(
        ewoksgraph,
        varinfo=varinfo,
        execinfo=execinfo,
        task_options=task_options,
        error_on_duplicates=error_on_duplicates,
    )
    write_ows(owsgraph, destination)


class OwsNodeWrapper:
    """
    Only part of the API used by scheme_to_ows_stream.
    Mimics the orange 'SchemeNode' API
    """

    _node_desc = namedtuple(
        "NodeDescription",
        ["name", "qualified_name", "version", "project_name"],
    )

    def __init__(self, orangeid: int, node_attrs: dict, native: bool = False):
        self.id = str(orangeid)
        ows = node_attrs.get("ows", dict())
        node_id = node_attrs["id"]
        node_label = get_node_label(node_id, node_attrs)
        self.title = ows.get("title", node_label)
        position = ows.get("position", (0.0, 0.0))
        # Orange expects a tuple literal and JSON has no tuples
        self.position = tuple(position) if isinstance(position, list) else position
        default_name = node_attrs["qualified_name"].split(".")[-1]
        self.description = self._node_desc(
            name=node_attrs.get("name", ows.get("name", default_name)),
            qualified_name=node_attrs["qualified_name"],
            project_name=node_attrs["project_name"],
            version=ows.get("version", ""),  # widget version
        )
        default_inputs = node_attrs.get("default_inputs", list())
        default_inputs = {item["name"]: item["value"] for item in default_inputs}
        if native:
            self.properties = default_inputs
        else:
            self.properties = {"_ewoks_default_inputs": default_inputs}
        # Note: OWEwoksBaseWidget must have these settings, otherwise
        #       `WidgetsScheme.sync_node_properties` will remove the
        #       unknown properties
        self.properties.update(
            {
                "_ewoks_varinfo": node_attrs.get("varinfo", dict()),
                "_ewoks_execinfo": node_attrs.get("execinfo", dict()),
                "_ewoks_task_options": node_attrs.get("task_options", dict()),
                "_ewoks_node_id": node_id,
            }
        )

    def __str__(self):
        return self.title


class OwsSchemeWrapper:
    """
    Only the part of the scheme API used by scheme_to_ows_stream.
    """

    _link = namedtuple(
        "Link",
        ["source_node", "sink_node", "source_channel", "sink_channel", "enabled"],
    )
    _link_channel = namedtuple(
        "Linkchannel",
        ["name", "id"],
    )

    def __init__(
        self,
        graph,
        varinfo: Optional[dict] = None,
        execinfo: Optional[dict] = None,
        task_options: Optional[dict] = None,
        error_on_duplicates: bool = True,
    ):
        if isinstance(graph, TaskGraph):
            graph = graph.dump()

        graph_attrs = graph.get("graph", {})

        self.title = graph_attrs.get("id", "")
        self._description = graph_attrs.get("label", "")

        self._ewoks_graph_attrs = {
            k: v for k, v in graph_attrs.items() if k not in ("id", "label", "ows")
        }
        requirements = self._ewoks_graph_attrs.get("requirements")
        if isinstance(requirements, dict) and requirements.get("bootstrap"):
            # For example `ewoks convert` only adds ewoks and ewoksorange
            self._ewoks_graph_attrs["requirements"] = add_bootstrap_distributions(
                requirements
            )

        ows = graph_attrs.get("ows", dict())
        self._annotations = [
            _deserialize_annotation(annotation)
            for annotation in ows.get("annotations", list())
        ]

        self._nodes = dict()  # the keys of this dictionary never used
        self._widget_classes = dict()
        for orangeid, node_attrs in enumerate(graph["nodes"]):
            task_type, task_info = task_executable_info(node_attrs["id"], node_attrs)
            if task_type == "class":
                # ewoksorange widget
                widget_class, node_attrs["project_name"] = task_to_widget(
                    task_info["task_identifier"],
                    error_on_duplicates=error_on_duplicates,
                )
                node_attrs["name"] = widget_class.name
                # Ewoks Task qualified name in case of `DefaultOwWidget`
                node_attrs["qualified_name"] = qualname(widget_class)
                if varinfo:
                    node_attrs["varinfo"] = varinfo
                if execinfo:
                    node_attrs["execinfo"] = execinfo
                if task_options:
                    node_attrs["task_options"] = task_options
                self._nodes[node_attrs["id"]] = OwsNodeWrapper(
                    orangeid, node_attrs, native=False
                )
                self._widget_classes[node_attrs["id"]] = widget_class
            elif task_type == "generated":
                # native widgets use-case
                widget_class = import_qualname(node_attrs["task_identifier"])
                if issubclass(widget_class, OWBaseWidget):
                    node_attrs["qualified_name"] = qualname(widget_class)
                    node_attrs["project_name"] = _native_widget_project_name(
                        widget_class
                    )

                    self._nodes[node_attrs["id"]] = OwsNodeWrapper(
                        orangeid, node_attrs=node_attrs, native=True
                    )
                    self._widget_classes[node_attrs["id"]] = widget_class
                else:
                    raise ValueError(
                        "'generated' task other than native orange widget are not supported"
                    )
            else:
                raise ValueError(
                    f"Orange workflows only support task of types 'class' or 'generated'. Got {task_type!r}"
                )

        self._runtime_env = dict()

        self.links = list()
        self.missing_links = list()
        for link in graph["links"]:
            self._convert_link(link)

    @property
    def nodes(self):
        return list(self._nodes.values())

    @property
    def annotations(self):
        return self._annotations

    @property
    def description(self):
        return self._description

    @property
    def ewoks_graph_attrs(self) -> Optional[dict]:
        """Extra ewoks graph attributes beyond id/label/ows, plus missing_links."""
        info = dict(self._ewoks_graph_attrs)
        if self.missing_links:
            info["missing_links"] = self.missing_links
        return info if info else None

    def get_runtime_env(self, key, default=None):
        return self._runtime_env.get(key, default)

    def set_runtime_env(self, key, value):
        self._runtime_env[key] = value

    def _convert_link(self, link):
        """In Orange, a link must transfer data"""
        try:
            source_node = self._nodes[link["source"]]
            sink_node = self._nodes[link["target"]]
            source_class = self._widget_classes[link["source"]]
            sink_class = self._widget_classes[link["target"]]
            data_mapping = link.get("data_mapping", None)
            if not data_mapping:
                logger.warning(
                    "link '%s' -> '%s' cannot be created in Orange because it has no data transfer",
                    source_node,
                    sink_node,
                )
                self.missing_links.append(link)
                return
            for item in data_mapping:
                target_name = item["target_input"]
                source_name = item["source_output"]
                target_name = signal_ewoks_to_orange_name(
                    sink_class, "inputs", target_name
                )
                source_name = signal_ewoks_to_orange_name(
                    source_class, "outputs", source_name
                )
                sink_channel = self._link_channel(name=target_name, id=sink_node.id)
                source_channel = self._link_channel(name=source_name, id=source_node.id)
                link2 = self._link(
                    source_node=source_node,
                    sink_node=sink_node,
                    source_channel=source_channel,
                    sink_channel=sink_channel,
                    enabled=True,
                )
                self.links.append(link2)
        except Exception as e:
            raise RuntimeError(
                f"Failed to create link '{link['source']}' -> '{link['target']}'"
            ) from e

    def window_group_presets(self):
        return list()


_EWOKS_GRAPH_ATTRS_TAG = "ewoks_graph_attrs"


@contextmanager
def _preserve_stream_position(source: Union[str, os.PathLike, IO]) -> Iterator[None]:
    if isinstance(source, (str, os.PathLike)) or not source.seekable():
        yield
        return
    pos = source.tell()
    try:
        yield
    finally:
        source.seek(pos)


def _read_ewoks_graph_attrs(source: Union[str, IO]) -> Optional[dict]:
    """Extract ewoks graph attributes from the dedicated XML element, if present."""
    try:
        with _preserve_stream_position(source):
            root = xml_parse(source).getroot()
        elem = root.find(_EWOKS_GRAPH_ATTRS_TAG)
        if elem is not None and elem.text:
            return json.loads(elem.text)
    except Exception:
        logger.debug("Failed to read ewoks graph attributes", exc_info=True)
    return None


def _update_ewoks_graph_attrs(scheme: Scheme, requirements: Optional[dict]) -> None:
    """Replace the requirements of the workflow. Remove them when `requirements`
    is `None`. The requirements follow the latest graph schema: `schema_version`
    is set to it."""
    ewoks_attrs = dict(scheme.get_runtime_env(_EWOKS_GRAPH_ATTRS_TAG) or {})
    ewoks_attrs.pop("requirements", None)
    if requirements is not None:
        ewoks_attrs["requirements"] = requirements
        ewoks_attrs["schema_version"] = str(LATEST_VERSION)
    scheme.set_runtime_env(_EWOKS_GRAPH_ATTRS_TAG, ewoks_attrs or None)


def read_ows(source: Union[str, IO]) -> ReadSchemeType:
    """Read an Orange Workflow Scheme from a file or a stream."""
    with _preserve_stream_position(source):
        return _original_parse_ows_stream(source)


def write_ows(scheme: OwsSchemeWrapper, destination: Union[str, IO]):
    """Write an Orange Workflow Scheme. The ewoks node id's
    are lost because Orange uses node index numbers as id's.
    """
    if not isinstance(scheme, OwsSchemeWrapper):
        raise TypeError(scheme, type(scheme))
    tree = _scheme_to_etree(scheme, data_format="literal", pickle_fallback=True)
    root = tree.getroot()
    if not _HAS_SCHEME_TO_ETREE_2_0:
        for node in root.find("nodes"):
            del node.attrib["scheme_node_type"]
    ewoks_attrs = scheme.ewoks_graph_attrs
    if ewoks_attrs is not None:
        elem = ElementTree.SubElement(root, _EWOKS_GRAPH_ATTRS_TAG)
        elem.text = json.dumps(ewoks_attrs)
    readwrite.indent(root, 0)
    if isinstance(destination, str) and os.path.dirname(destination):
        os.makedirs(os.path.dirname(destination), exist_ok=True)
    tree.write(destination, encoding="utf-8", xml_declaration=True)


def _serialize_annotation(annotation: readwrite._annotation) -> dict:
    data = _serialize_namedtuple(annotation)
    data["params"] = _serialize_namedtuple(data["params"])
    return data


def _serialize_namedtuple(ntuple: NamedTuple):
    return dict(zip(ntuple._fields, ntuple))


def _deserialize_annotation(annotation: dict) -> annotations.BaseSchemeAnnotation:
    params = dict(annotation["params"])
    if annotation["type"] == "text":
        params["rect"] = tuple(params.pop("geometry"))
        return annotations.SchemeTextAnnotation(**params)
    if annotation["type"] == "arrow":
        start, end = params.pop("geometry")
        start = tuple(start)
        end = tuple(end)
        return annotations.SchemeArrowAnnotation(start, end, **params)
    raise ValueError("cannot deserialize annotation params")


def _patched_parse_ows_stream(*args, **kwargs) -> ReadSchemeType:
    """Add missing widgets to the `ewoksnowidget` Orange3 add-on when
    parsing `.ows` streams.
    """
    scheme = _original_parse_ows_stream(*args, **kwargs)
    for node in scheme.nodes:
        if (
            node.qualified_name.startswith("orangecontrib.ewoksnowidget.widgets.")
            and node.name
        ):
            try:
                _ = task_to_widget(node.name)
            except ImportError:
                logger.error("Ewoks task cannot be imported: %r", node.name)
    return scheme


def patch_parse_ows_stream():
    for module in _READWRITE_MODULES:
        module.parse_ows_stream = _patched_parse_ows_stream


_original_scheme_to_etree = readwrite.scheme_to_etree
_original_scheme_to_etree_2_0 = (
    readwrite.scheme_to_etree_2_0 if _HAS_SCHEME_TO_ETREE_2_0 else None
)
_original_safe_scheme_to_ows_stream = (
    readwrite.safe_scheme_to_ows_stream if _HAS_SCHEME_TO_ETREE_2_0 else None
)
_original_scheme_load = {module: module.scheme_load for module in _READWRITE_MODULES}


def _make_patched_scheme_load(original_scheme_load: Callable) -> Callable:
    """Wrap a `scheme_load` implementation so that `_EWOKS_GRAPH_ATTRS_TAG` is
    preserved across a live canvas edit/save round-trip.
    """

    def _patched_scheme_load(scheme, stream, *args, **kwargs):
        ewoks_attrs = _read_ewoks_graph_attrs(stream)
        scheme = original_scheme_load(scheme, stream, *args, **kwargs)
        if ewoks_attrs is not None:
            scheme.set_runtime_env(_EWOKS_GRAPH_ATTRS_TAG, ewoks_attrs)
        return scheme

    return _patched_scheme_load


def _scheme_to_etree(scheme, data_format="literal", pickle_fallback=False):
    """Serialize a scheme to an ElementTree.

    Use `scheme_to_etree_2_0` when available (orange-canvas-core>=0.2.11) and
    fall back to `scheme_to_etree` for older versions.
    """
    if _HAS_SCHEME_TO_ETREE_2_0:
        serializer = (
            readwrite.default_serializer_with_pickle_fallback
            if pickle_fallback
            else readwrite.default_serializer
        )
        return _original_scheme_to_etree_2_0(
            scheme, data_serializer=partial(serializer, data_format=data_format)
        )
    return _original_scheme_to_etree(
        scheme, data_format=data_format, pickle_fallback=pickle_fallback
    )


def _make_patched_scheme_to_etree(
    original: Optional[Callable],
) -> Optional[Callable]:
    """Wrap a `scheme_to_etree*` implementation so that `_EWOKS_GRAPH_ATTRS_TAG`
    is re-attached after serialization.
    """

    if original is None:
        return None

    def _patched_scheme_to_etree(scheme, *args, **kwargs):
        tree = original(scheme, *args, **kwargs)
        ewoks_attrs = scheme.get_runtime_env(_EWOKS_GRAPH_ATTRS_TAG)
        if ewoks_attrs is not None:
            elem = ElementTree.SubElement(tree.getroot(), _EWOKS_GRAPH_ATTRS_TAG)
            elem.text = json.dumps(ewoks_attrs)
        return tree

    return _patched_scheme_to_etree


def _make_patched_safe_scheme_to_ows_stream(
    original: Optional[Callable],
) -> Optional[Callable]:
    """Wrap `safe_scheme_to_ows_stream` so that `_EWOKS_GRAPH_ATTRS_TAG` is
    re-attached when saving a safe copy.
    """

    if original is None:
        return None

    def _patched_safe_scheme_to_ows_stream(
        scheme, stream, warning_handler=None, pretty=False
    ):
        ewoks_attrs = scheme.get_runtime_env(_EWOKS_GRAPH_ATTRS_TAG)
        if ewoks_attrs is None:
            original(scheme, stream, warning_handler=warning_handler, pretty=pretty)
            return
        buffer = io.BytesIO()
        original(scheme, buffer, warning_handler=warning_handler, pretty=pretty)
        buffer.seek(0)
        tree = xml_parse(buffer)
        root = tree.getroot()
        elem = ElementTree.SubElement(root, _EWOKS_GRAPH_ATTRS_TAG)
        elem.text = json.dumps(ewoks_attrs)
        # Indent again, because the new element was added after Orange's own indentation.
        if pretty:
            readwrite.indent(root, 0)
        tree.write(stream, encoding="utf-8", xml_declaration=True)

    return _patched_safe_scheme_to_ows_stream


_patched_scheme_to_etree_2_0 = _make_patched_scheme_to_etree(
    _original_scheme_to_etree_2_0
)
_patched_scheme_to_etree = _make_patched_scheme_to_etree(_scheme_to_etree)
_patched_safe_scheme_to_ows_stream = _make_patched_safe_scheme_to_ows_stream(
    _original_safe_scheme_to_ows_stream
)


def patch_scheme_to_etree():
    readwrite.scheme_to_etree = _patched_scheme_to_etree
    if _HAS_SCHEME_TO_ETREE_2_0:
        readwrite.scheme_to_etree_2_0 = _patched_scheme_to_etree_2_0
        readwrite.safe_scheme_to_ows_stream = _patched_safe_scheme_to_ows_stream


def patch_scheme_load():
    for module, original in _original_scheme_load.items():
        module.scheme_load = _make_patched_scheme_load(original)
