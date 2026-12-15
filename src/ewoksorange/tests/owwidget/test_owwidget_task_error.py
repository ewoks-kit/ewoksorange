import pytest
from ewokscore import missing_data
from ewokscore.model import BaseInputModel
from ewokscore.task import Task
from ewokscore.variable import Variable
from orangecanvas.registry import WidgetDescription
from orangecanvas.scheme.node import UserMessage
from orangewidget.widget import Msg

from ...gui.orange_utils.orange_imports import OWBaseWidget
from ...gui.owwidgets.base import OWEwoksBaseWidget
from ...gui.qt_utils.app import wait_until
from ..executor.tasks import IgnoreStopTask


class _Inputs(BaseInputModel):
    length: int


class _RequireLength(Task, input_model=_Inputs):
    def run(self):
        if self.inputs.length < 0:
            raise ValueError("Length must be positive.")
        if self.inputs.length == 0:
            raise ValueError


class _LengthWidget(
    OWEwoksBaseWidget, ewokstaskclass=_RequireLength, concurrency="sync"
):
    name = "Test length"

    class Error(OWBaseWidget.Error):
        other = Msg("Another error.")


class _ThreadedLengthWidget(OWEwoksBaseWidget, ewokstaskclass=_RequireLength):
    name = "Test threaded length"


class _ProcessWidget(
    OWEwoksBaseWidget,
    ewokstaskclass=IgnoreStopTask,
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
    widget.Error.other()
    widget.set_dynamic_input("length", value)
    future = widget.execute_ewoks_task()
    assert isinstance(future.task_exception(), ValueError)
    assert widget.Error.task_failed.is_shown()
    assert str(widget.Error.task_failed) == f"Task failed: {message}"

    widget.set_dynamic_input("length", 1)
    assert widget.execute_ewoks_task().succeeded()
    assert not widget.Error.task_failed.is_shown()
    assert widget.Error.other.is_shown()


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
def test_missing_input_clears_error(ewoksorange_qtapp, value):
    widget = _LengthWidget()
    widget.set_dynamic_input("length", -1)
    widget.execute_ewoks_task()
    assert widget.Error.task_failed.is_shown()

    widget.set_dynamic_input("length", value)
    assert widget.execute_ewoks_task().task_exception() is not None
    assert not widget.Error.task_failed.is_shown()


def test_invalid_input_shows_validation_error(ewoksorange_qtapp):
    widget = _LengthWidget()
    widget.set_dynamic_input("length", "invalid")
    error = widget.execute_ewoks_task().task_exception()
    assert "length" in str(error)
    assert widget.Error.task_failed.is_shown()
    assert str(widget.Error.task_failed) == f"Task failed: {error}"


def test_input_cannot_load(ewoksorange_qtapp, tmp_path):
    widget = _LengthWidget()
    widget.set_dynamic_input("length", Variable(varinfo={"root_uri": str(tmp_path)}))
    future = widget.execute_ewoks_task()
    assert future.task_exception() is not None
    assert widget.Error.task_failed.is_shown()
    assert "could not be loaded" in str(widget.Error.task_failed)


def test_pending_tasks_use_their_submitted_inputs(ewoksorange_qtapp):
    widget = _ThreadedLengthWidget()
    messages = {}

    def record_error(future):
        error = widget.Error.task_failed
        messages[future] = str(error) if error.is_shown() else None

    widget.task_executor.failed.connect(record_error)
    try:
        missing = widget.execute_ewoks_task_without_propagation()
        widget.set_dynamic_input("length", -1)
        invalid = widget.execute_ewoks_task_without_propagation()
        widget.set_dynamic_input("length", None)
        assert wait_until(lambda: not widget.has_pending_task())
        assert messages == {
            missing: None,
            invalid: "Task failed: Length must be positive.",
        }
    finally:
        widget.onDeleteWidget()


def test_killed_task_clears_error(ewoksorange_qtapp):
    widget = _ProcessWidget()
    try:
        widget.set_dynamic_input("duration", -1)
        widget.execute_ewoks_task()
        assert wait_until(lambda: not widget.has_pending_task(), timeout=20)
        assert widget.Error.task_failed.is_shown()

        widget.set_dynamic_input("duration", 60)
        future = widget.execute_ewoks_task()
        assert future.kill()
        assert wait_until(lambda: not widget.has_pending_task(), timeout=20)
        assert future.killed()
        assert not widget.Error.task_failed.is_shown()
    finally:
        widget.onDeleteWidget()
