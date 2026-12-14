NAME = "Ewoks Test"

DESCRIPTION = "Short Test Description"

LONG_DESCRIPTION = "Long Test Description"

ICON = "icons/category.svg"

BACKGROUND = "light-blue"


def widget_discovery(discovery):
    """Do not show any widgets by default."""
    pass


def enable_ewokstest_category():
    global widget_discovery
    try:
        del widget_discovery
    except NameError:
        pass


def is_ewokstest_category_enabled() -> bool:
    try:
        widget_discovery(None)
    except NameError:
        return True
    return False
