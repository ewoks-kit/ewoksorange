import pytest
from ewokscore import missing_data
from ewokscore.model import BaseInputModel
from ewokscore.task import Task
from ewokscore.task import TaskInputError
from ewokscore.variable import Variable
from orangecanvas.registry import WidgetDescription
from orangecanvas.scheme.node import UserMessage
from orangewidget.widget import Msg

from ...gui.orange_utils.orange_imports import OWBaseWidget
from ...gui.owwidgets.base import OWEwoksBaseWidget
from ...gui.qt_utils.app import wait_until
from ..executor.tasks import AddTask


class _Inputs(BaseInputModel):
    length: int


class _RequireLength(Task, input_model=_Inputs):
    def run(self):
        if self.inputs.length < 0:
            raise ValueError("Length must be positive.")
        if self.inputs.length == 0:
            raise ValueError()


class _LengthWidget(
    OWEwoksBaseWidget, ewokstaskclass=_RequireLength, concurrency="sync"
):
    name = "Test length"

    class Error(OWBaseWidget.Error):
        task_failed = Msg("Import failed: {reason}")


class _ProcessWidget(
    OWEwoksBaseWidget,
    ewokstaskclass=AddTask,
    concurrency="process",
    max_workers=1,
):
    name = "Test process"


@pytest.mark.parametrize(
    ("value", "message"),
    [(-1, "Length must be positive."), (0, "ValueError")],
)
def test_failure_then_success(ewoksorange_qtapp, value, message):
    widget = _LengthWidget()
    widget.Error.task_failed(reason="File missing.")
    widget.set_dynamic_input("length", value)
    future = widget.execute_ewoks_task()
    assert isinstance(future.task_exception(), ValueError)
    assert sorted(_errors(widget)) == [
        "Import failed: File missing.",
        f"Task failed: {message}",
    ]

    widget.set_dynamic_input("length", 1)
    assert widget.execute_ewoks_task().succeeded()
    assert _errors(widget) == ["Import failed: File missing."]


def test_task_error_on_canvas(orange_canvas_handler):
    scheme = orange_canvas_handler.scheme
    node = scheme.new_node(WidgetDescription(**_LengthWidget.get_widget_description()))
    widget = scheme.widget_for_node(node)

    def node_errors():
        return [
            message.contents
            for message in node.state_messages()
            if message.severity == UserMessage.Error and message.contents
        ]

    widget.set_dynamic_input("length", -1)
    widget.execute_ewoks_task()
    expected = "Task failed: Length must be positive."
    assert [message.text for message in widget.message_bar.messages()] == [expected]
    assert node_errors() == [expected]

    widget.set_dynamic_input("length", 1)
    assert widget.execute_ewoks_task().succeeded()
    assert not widget.message_bar.messages()
    assert not node_errors()


@pytest.mark.parametrize(
    "value", [None, missing_data.MISSING_DATA, Variable(value=None), Variable()]
)
def test_missing_input_shows_error(ewoksorange_qtapp, value):
    widget = _LengthWidget()
    widget.set_dynamic_input("length", -1)
    widget.execute_ewoks_task()
    previous = _errors(widget)
    assert previous == ["Task failed: Length must be positive."]

    widget.set_dynamic_input("length", value)
    assert _errors(widget) == previous

    error = widget.execute_ewoks_task().task_exception()
    assert isinstance(error, TaskInputError)
    assert "length" in str(error)
    assert _errors(widget) == [f"Task failed: {error}"]


def test_invalid_input_shows_validation_error(ewoksorange_qtapp):
    widget = _LengthWidget()
    widget.set_dynamic_input("length", "invalid")
    error = widget.execute_ewoks_task().task_exception()
    assert isinstance(error, TaskInputError)
    (message,) = widget.message_bar.messages()
    assert message.text.startswith("Task failed: Invalid task inputs")
    assert "length" in message.informativeText
    assert "valid integer" in message.informativeText
    assert f"{message.text}\n{message.informativeText}" == f"Task failed: {error}"


def test_input_cannot_load(ewoksorange_qtapp, tmp_path):
    widget = _LengthWidget()
    widget.set_dynamic_input("length", Variable(varinfo={"root_uri": str(tmp_path)}))
    future = widget.execute_ewoks_task()
    assert isinstance(future.task_exception(), TaskInputError)
    (message,) = _errors(widget)
    assert "could not be loaded" in message
    assert "length" in message


def test_killed_task_shows_error(ewoksorange_qtapp):
    widget = _ProcessWidget()
    try:
        widget.update_dynamic_inputs(a=1, fail=True)
        widget.execute_ewoks_task_without_propagation()
        assert wait_until(lambda: not widget.has_pending_task(), timeout=20)
        (previous,) = widget.message_bar.messages()
        assert "intentional failure" in previous.text

        started = []
        widget.task_executor.started.connect(started.append)
        widget.update_dynamic_inputs(fail=False, delay=60)
        future = widget.execute_ewoks_task()
        assert wait_until(lambda: future in started, timeout=20)
        running_messages = _errors(widget)
        assert future.kill()
        assert running_messages == [previous.text]
        assert wait_until(lambda: not widget.has_pending_task(), timeout=20)
        assert future.killed()
        assert _errors(widget) == ["Task failed: The task was killed"]
    finally:
        widget.task_executor.shutdown(wait=True)
        widget.onDeleteWidget()


def _errors(widget):
    return [str(message) for message in widget.Error.active]
