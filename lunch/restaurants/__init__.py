"""One small module per restaurant. Importing a module registers its restaurant."""

import importlib
import pkgutil


def load_all() -> None:
    """Import every restaurant, so that each registers itself."""
    for module in pkgutil.walk_packages(__path__, __name__ + "."):
        importlib.import_module(module.name)
