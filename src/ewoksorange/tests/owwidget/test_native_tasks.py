import warnings

import pytest
from AnyQt import QtCore
from orangewidget.settings import Setting
from orangewidget.widget import Input
from orangewidget.widget import Output

from ...gui.owwidgets.base import OWWidget
from ...gui.workflows.task_wrappers import owwidget_task_wrapper
from ...orange_version import ORANGE_VERSION
from ..utils import execute_task


class NativeNewStyleWidget(OWWidget):
    name = "native"

    class Inputs:
        a = Input("A", object)
        b = Input("B", object)

    class Outputs:
        result = Output("A + B", object)

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self._a = 0
        self._b = 0

    @Inputs.a
    def set_a(self, value):
        self._a = value
        self.Outputs.result.send(self._a + self._b)

    @Inputs.b
    def set_b(self, value):
        self._b = value
        self.Outputs.result.send(self._a + self._b)


class NativeOldStyleWidget(OWWidget):
    name = "native"
    inputs = [("A", object, "set_a"), ("B", object, "set_b")]
    outputs = [("A + B", object)]  # dict does not work

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self._a = 0
        self._b = 0

    def set_a(self, value):
        self._a = value
        self.send("A + B", self._a + self._b)

    def set_b(self, value):
        self._b = value
        self.send("A + B", self._a + self._b)


class NativeDelayedWidget(OWWidget):
    name = "native delayed"

    class Inputs:
        a = Input("A", object)

    class Outputs:
        result = Output("A", object)

    @Inputs.a
    def set_a(self, value):
        QtCore.QTimer.singleShot(100, lambda: self.Outputs.result.send(value))


@pytest.mark.parametrize("widget_class", [NativeOldStyleWidget, NativeNewStyleWidget])
def test_execute_native_widget(ewoksorange_qtapp, widget_class):
    if widget_class is NativeOldStyleWidget:
        inputs = {"A": 5, "B": 6}
        expected = {"A + B": 11}
    else:
        inputs = {"a": 5, "b": 6}
        expected = {"result": 11}
    result = execute_task(widget_class, inputs=inputs)
    assert result == expected, result


def test_execute_python_script(ewoksorange_qtapp):
    if ORANGE_VERSION == ORANGE_VERSION.latest_oasys:
        from oasys2.widgets.tools.ow_python_script import OWPythonScript
        from oasys2.widgets.tools.ow_python_script import Script

        settings = {
            "auto_execute": True,
            "currentScriptIndex": 0,
            "libraryListSource": [Script("test_script", "out_object = [1, 2, 3]")],
        }
        expected = {"object": [1, 2, 3]}
    elif ORANGE_VERSION == ORANGE_VERSION.latest_orange:
        from Orange.widgets.data.owpythonscript import OWPythonScript

        settings = {
            "scriptText": "out_object = [1, 2, 3]",
            "scriptLibrary": [],
            "__version__": 2,
        }
        expected = {
            "data": None,
            "learner": None,
            "classifier": None,
            "object": [1, 2, 3],
        }
    else:
        pytest.skip("Requires the Orange3 or OASYS2 python script widget")

    result = execute_task(OWPythonScript, settings=settings)
    assert result == expected, result


def test_execute_delayed_native_widget_twice(ewoksorange_qtapp):
    for value in (1, 2):
        result = execute_task(NativeDelayedWidget, inputs={"a": value})
        assert result == {"result": value}


class NativeWidgetWithSetting(OWWidget):
    name = "native with setting"
    factor = Setting(1)

    class Inputs:
        a = Input("A", object)

    class Outputs:
        result = Output("A * factor", object)

    @Inputs.a
    def set_a(self, value):
        self.Outputs.result.send(value * self.factor)


def test_native_widget_setting_as_task_input(ewoksorange_qtapp):
    task_cls = owwidget_task_wrapper(f"{__name__}.NativeWidgetWithSetting")
    with warnings.catch_warnings():
        warnings.simplefilter("error")
        task = task_cls(inputs={"a": 2, "factor": 3})
    task.execute()
    assert task.get_output_values() == {"result": 6}
