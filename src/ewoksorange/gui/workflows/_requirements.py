import copy
import importlib.metadata
import threading
from concurrent.futures import Future
from typing import Dict
from typing import Optional
from typing import Tuple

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
        result = requirements.generate_requirements(bootstrap=_bootstrap())
    except BaseException as ex:
        future.set_exception(ex)
    else:
        future.set_result(result)


def _bootstrap() -> Dict[str, str]:
    return {"ewoksorange": importlib.metadata.version("ewoksorange")}


_QT_DISTRIBUTIONS = {
    "pyqt5": "PyQt5",
    "pyqt6": "PyQt6",
    "pyside2": "PySide2",
    "pyside6": "PySide6",
}


def add_qt_binding_to_bootstrap(requirements: dict) -> dict:
    """Requirements of an `.ows` workflow with the Qt binding of the current
    environment added to the bootstrap distributions: loading an `.ows` workflow
    requires Qt, which is an optional dependency of ewoksorange.

    Returns a copy when the Qt binding is added; requirements without bootstrap
    distributions are returned unchanged.
    """
    bootstrap = (
        requirements.get("bootstrap") if isinstance(requirements, dict) else None
    )
    if not isinstance(bootstrap, dict) or not bootstrap.get("distributions"):
        return requirements
    qt_binding = _qt_binding_distribution()
    if qt_binding is None:
        return requirements
    name, version = qt_binding
    if name in bootstrap["distributions"]:
        return requirements
    requirements = copy.deepcopy(requirements)
    requirements["bootstrap"]["distributions"][name] = version
    return requirements


def _qt_binding_distribution() -> Optional[Tuple[str, str]]:
    """Name and version of the distribution of the Qt binding in use."""
    name = _QT_DISTRIBUTIONS.get(AnyQt.USED_API or "")
    if name is None:
        return None
    try:
        return name, importlib.metadata.version(name)
    except importlib.metadata.PackageNotFoundError:
        return None
