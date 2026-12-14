import copy
import importlib.metadata
import threading
from concurrent.futures import Future
from typing import Dict
from typing import Optional

import AnyQt.QtCore  # noqa: F401 selects the Qt binding (`AnyQt.USED_API`)
from ewokscore import requirements

_lock = threading.Lock()
_last_thread: Optional[threading.Thread] = None


def generate_requirements_in_background() -> "Future[dict]":
    """Generate the requirements of the current Python environment in a daemon
    thread."""
    global _last_thread
    future = Future()
    with _lock:
        thread = threading.Thread(
            target=_generate,
            args=(future, _last_thread),
            name="ewoks-requirements",
            daemon=True,
        )
        _last_thread = thread
        thread.start()
    return future


def _generate(future: Future, previous: Optional[threading.Thread]) -> None:
    # One generation at a time: it reuses the result that ewokscore cached
    # for the previous one.
    if previous is not None:
        previous.join()
    if not future.set_running_or_notify_cancel():
        return
    try:
        result = add_bootstrap_distributions(requirements.generate_requirements())
    except BaseException as ex:
        future.set_exception(ex)
    else:
        future.set_result(result)


def add_bootstrap_distributions(requirements: dict) -> dict:
    """Copy of the requirements with the distributions needed to load a workflow
    saved by ewoksorange added to its bootstrap distributions. Distributions that
    are already pinned are kept."""
    requirements = copy.deepcopy(requirements)
    bootstrap = requirements.pop("bootstrap", None) or {}
    pinned = bootstrap.get("distributions") or {}
    bootstrap["distributions"] = {**_ewoksorange_bootstrap_distributions(), **pinned}
    requirements["bootstrap"] = bootstrap
    return requirements


def _ewoksorange_bootstrap_distributions() -> Dict[str, str]:
    """Distributions needed to load an `.ows` workflow: ewoksorange and its Qt
    binding, which is an optional dependency of ewoksorange."""
    distributions = {"ewoksorange": importlib.metadata.version("ewoksorange")}
    qt_binding = _QT_DISTRIBUTIONS.get(AnyQt.USED_API or "")
    if qt_binding:
        try:
            distributions[qt_binding] = importlib.metadata.version(qt_binding)
        except importlib.metadata.PackageNotFoundError:
            pass
    return distributions


_QT_DISTRIBUTIONS = {
    "pyqt5": "PyQt5",
    "pyqt6": "PyQt6",
    "pyside2": "PySide2",
    "pyside6": "PySide6",
}
