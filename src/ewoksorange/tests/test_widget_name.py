import logging

from AnyQt.QtGui import QAction
from ewokscore.tests.examples.tasks.sumtask import SumTask

from ..gui.owwidgets import base as owwidget_base
from ..gui.owwidgets.nothread import OWEwoksWidgetNoThread
from .utils import execute_task


class OWSumTask(OWEwoksWidgetNoThread, ewokstaskclass=SumTask):
    pass


class OWSumTaskWithOnlineDoc(OWSumTask):
    online_doc_url = "https://example.org/widget-doc"


def test_widget_without_explicit_name():
    result = execute_task(OWSumTask, inputs={"a": 10, "b": 3})
    assert result == {"result": 13}


def test_widget_has_orange_help_action(ewoksorange_qtapp):
    widget = OWSumTask()
    assert widget.findChild(QAction, "action-help") is not None


def test_missing_orange_help_action_is_logged(ewoksorange_qtapp, caplog, monkeypatch):
    monkeypatch.setattr(
        OWSumTaskWithOnlineDoc,
        "findChild",
        lambda self, *args, **kwargs: None,
    )
    with caplog.at_level(logging.ERROR, logger="ewoksorange.gui.owwidgets.base"):
        OWSumTaskWithOnlineDoc()
    assert "no Orange help action" in caplog.text


def test_widget_online_doc_url(ewoksorange_qtapp, monkeypatch):
    opened_urls = []

    def open_url(url):
        opened_urls.append(url.toString())
        return True

    monkeypatch.setattr(owwidget_base.QDesktopServices, "openUrl", open_url)

    widget_without_doc = OWSumTask()
    help_action = widget_without_doc.findChild(QAction, "action-help")
    assert help_action is not None
    help_action.setEnabled(True)
    help_action.trigger()
    assert opened_urls == []

    widget_with_doc = OWSumTaskWithOnlineDoc()
    help_action = widget_with_doc.findChild(QAction, "action-help")
    assert help_action is not None
    help_action.setEnabled(True)
    help_action.trigger()
    assert opened_urls == ["https://example.org/widget-doc"]
