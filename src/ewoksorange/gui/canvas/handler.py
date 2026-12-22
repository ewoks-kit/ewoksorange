import gc
import importlib.metadata
import logging
import time
from typing import Any
from typing import Dict

from AnyQt.QtCore import QCoreApplication
from AnyQt.QtCore import QEvent
from AnyQt.QtCore import Qt
from orangecanvas import config as canvasconfig
from orangecanvas.registry import set_global_registry
from orangecanvas.registry.qt import QtWidgetRegistry
from packaging.version import Version

from ...orange_version import ORANGE_VERSION

if ORANGE_VERSION == ORANGE_VERSION.latest_orange:
    from Orange.canvas import config as orangeconfig
    from Orange.canvas.mainwindow import MainWindow as OWCanvasMainWindow
else:
    # from orangewidget.workflow.mainwindow import OWCanvasMainWindow  # ewoks-canvas CLI does not use this
    # Note: OASYS2's `OASYSMainWindow` is deliberately not used either. Its
    # constructor queries PyPI for add-on and internal-library updates.
    from orangecanvas.application.canvasmain import (
        CanvasMainWindow as OWCanvasMainWindow,
    )

    from . import config as orangeconfig

from ..orange_utils._signals import get_signal_orange_names
from ..orange_utils.orange_imports import OWBaseWidget
from ..orange_utils.signal_manager import SignalManagerWithScheme
from ..owwidgets.base import OWEwoksBaseWidget
from ..qt_utils import app as qt_app
from ..workflows.representation import ows_file_context
from .utils import get_orange_canvas

_logger = logging.getLogger(__name__)

_HAS_TRUSTED_WORKFLOWS = Version(
    importlib.metadata.version("orange-canvas-core")
) >= Version("0.2.11")


class OrangeCanvasHandler:
    """Run orange widget-based workflow manually (i.e. without executing the Qt application)"""

    def __init__(self):
        self.canvas = get_orange_canvas()
        self.__is_owner = self.canvas is None

    def __del__(self):
        self.close()

    def __enter__(self):
        if self.canvas is None:
            self._init_canvas()
            self.__is_owner = True
        return self

    def __exit__(self, *_):
        self.close()

    def _init_canvas(self):
        qt_app.ensure_qtapp()

        widget_registry = QtWidgetRegistry()
        set_global_registry(widget_registry)

        config = orangeconfig.Config()
        config.init()
        canvasconfig.set_default(config)
        widget_discovery = config.widget_discovery(widget_registry)
        widget_discovery.run(orangeconfig.widgets_entry_points())

        canvas = OWCanvasMainWindow()
        canvas.setAttribute(Qt.WA_DeleteOnClose)
        canvas.set_widget_registry(widget_registry)  # makes a copy of the registry

        self.canvas = canvas
        self.process_events()

    def close(self, force=False):
        if self.canvas is None or (not self.__is_owner and not force):
            return

        canvas, self.canvas = self.canvas, None
        self.process_events()

        # Do not prompt for saving modification:
        canvas.current_document().setModified(False)

        # `canvas.close()` only *schedules* deletion, as `QEvent.DeferredDelete`:
        # `WA_DeleteOnClose` queues the canvas itself, and its `closeEvent`
        # `deleteLater`s the outgoing scheme.
        canvas.close()
        self.process_events()

        # This test/no-GUI harness never runs a real `app.exec()`, so plain
        # `processEvents()` never flushes `QEvent.DeferredDelete`.
        # Force the flush explicitly.
        QCoreApplication.sendPostedEvents(None, QEvent.DeferredDelete)
        self.process_events()

        # Remove last reference to the canvas and garbage-collect
        # while processing events.
        del canvas
        while gc.collect():
            self.process_events()

    def load_graph(self, graph, **kwargs):
        with ows_file_context(graph, **kwargs) as filename:
            self.load_ows(filename)

    def load_ows(self, filename: str):
        if _HAS_TRUSTED_WORKFLOWS:
            self._trust_scheme(filename)
        self.canvas.load_scheme(filename)

    def _trust_scheme(self, filename: str) -> None:
        """Mark the scheme as trusted, so that loading it does not wait for the
        security confirmation of orange-canvas-core>=0.2.11."""
        manager = self.canvas._trusted_workflows
        with open(filename, "rb") as fileobj:
            file_hash = manager.workflow_file_hash(fileobj)
        manager.add_trusted_hash(file_hash, path=filename)

    @property
    def scheme(self):
        return self.canvas.current_document().scheme()

    @property
    def signal_manager(self) -> SignalManagerWithScheme:
        signal_manager = self.scheme.signal_manager
        if not isinstance(signal_manager, SignalManagerWithScheme):
            raise RuntimeError(
                "Orange signal manager was not patched before instantiated"
            )
        return signal_manager

    def iter_nodes(self):
        for node in self.scheme.nodes:
            yield node

    def process_events(self):
        qt_app.process_qtapp_events()

    def show(self):
        qt_app.process_qtapp_events()
        self.canvas.show()
        qt_app.get_qtapp().exec()

    def widgets_from_name(self, name: str):
        for node in self.iter_nodes():
            if node.title == name:
                yield self.scheme.widget_for_node(node)

    def widget_from_id(self, id: Any) -> OWBaseWidget:
        """Look up a widget by its ewoks node id (see
        `OWEwoksBaseWidget.get_ewoks_node_id`). Falls back to the
        scheme node position when never round-tripped through ewoks
        (e.g. hand-authored `.ows` files).
        """
        for widget in self.iter_widgets():
            if isinstance(widget, OWEwoksBaseWidget):
                if str(widget.get_ewoks_node_id()) == str(id):
                    return widget
        try:
            node = self.scheme.nodes[int(id)]
        except (ValueError, IndexError) as exc:
            raise RuntimeError(f"No Orange widget found for node {id!r}") from exc
        return self.scheme.widget_for_node(node)

    def iter_widgets(self):
        for node in self.iter_nodes():
            yield self.scheme.widget_for_node(node)

    def iter_widgets_with_name(self):
        for node in self.iter_nodes():
            yield node.title, self.scheme.widget_for_node(node)

    def iter_output_values(self):
        for name, widget in self.iter_widgets_with_name():
            yield name, self.get_task_output_values(widget)

    def get_output_values(self) -> Dict[str, dict]:
        return dict(self.iter_output_values())

    def get_task_output_values(self, widget) -> dict:
        """Output values of `widget`, keyed by Orange signal name.

        Ewoks widgets return their task's outputs directly. Native Orange
        widgets have no task, so their last-sent signal values (tracked by
        the signal manager) are returned instead.
        """
        if isinstance(widget, OWEwoksBaseWidget):
            task_future = widget._last_task_future
            if task_future is None or not task_future.succeeded():
                return dict()
            return task_future.output_values()
        signal_manager = self.signal_manager
        return {
            name: signal_manager.get_output_value(widget, name)
            for name in get_signal_orange_names(widget, "outputs")
            if signal_manager.has_output_value(widget, name)
        }

    def set_input_values(self, inputs: Dict[str, dict]) -> None:
        for name, widget in self.iter_widgets_with_name():
            for adict in inputs:
                if adict["label"] == name:
                    widget.update_default_inputs(**{adict["name"]: adict["value"]})

    def start_workflow(self):
        triggered = False
        for node in self.iter_nodes():
            if not any(self.scheme.find_links(sink_node=node)):
                widget = self.scheme.widget_for_node(node)
                triggered = True
                _logger.debug("Trigger workflow node %r", node.title)
                widget.handleNewSignals()
        if not triggered:
            _logger.warning("This workflow has no widgets that can be triggered")

    def wait_widgets(self, timeout=None, raise_error: bool = True):
        """Wait for the workflow to be over, i.e. no more triggers pending.

        This does not mean every widget was executed (e.g. a node skipped
        because an upstream node failed).
        """
        signal_manager = self.signal_manager
        widgets = list(self.iter_widgets())
        nodes = list(self.iter_nodes())
        t0 = time.time()

        while True:
            self.process_events()

            # Gather all Ewoks Task execution exceptions
            # when we intend to raise the first when the
            # workflow finished.
            exceptions = dict()
            if raise_error:
                for widget in widgets:
                    if not isinstance(widget, OWEwoksBaseWidget):
                        continue
                    task_future = widget._last_task_future
                    if task_future is None:
                        exception = widget.post_task_exception
                    else:
                        exception = (
                            task_future.task_exception() or widget.post_task_exception
                        )
                    if exception is not None:
                        exceptions[widget] = exception

            # Workflow "settled"? Meaning nothing happens anymore.
            #
            # "Settled" is split across three flags, each owned by a
            # different layer. ALL of them must read "not busy" for the
            # workflow to be settled.
            #
            # A flag is only allowed to switch to "not busy" once whatever
            # sits downstream of it already reflects that, so checking all
            # three together never gives a false "idle" reading.
            #
            # See doc/explanations/execution.rst ("Node settledness") for the
            # full reasoning.
            no_pending_signals = not signal_manager.has_pending()
            no_active_nodes = not any(signal_manager.is_active(node) for node in nodes)
            no_pending_tasks = not any(
                isinstance(widget, OWEwoksBaseWidget) and widget.has_pending_task()
                for widget in widgets
            )

            if no_pending_signals and no_active_nodes and no_pending_tasks:
                if exceptions:
                    raise next(iter(exceptions.values()))
                break

            # Should we wait longer for the workflow to finish?
            if timeout is not None:
                if (time.time() - t0) > timeout:
                    if exceptions:
                        raise next(iter(exceptions.values()))
                    raise TimeoutError(timeout)

            # Wait longer for the workflow to finish
            time.sleep(0.1)
