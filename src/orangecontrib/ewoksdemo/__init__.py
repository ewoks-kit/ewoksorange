NAME = "Ewoks Demo"

DESCRIPTION = "Ewoks Demo"

LONG_DESCRIPTION = "Ewoks Demo"

ICON = "icons/category.png"

BACKGROUND = "light-blue"


def widget_discovery(discovery):
    """Do not show any widgets by default."""
    pass


def enable_ewoksdemo_category():
    global widget_discovery
    try:
        del widget_discovery
    except NameError:
        pass


def is_ewoksdemo_category_enabled() -> bool:
    try:
        widget_discovery(None)
    except NameError:
        return True
    return False
