"""Test setup shared by the whole suite.

Importing omero.gateway first loads omero-py's generated model classes in
the order the library expects. Without it, a test module that happens to
import a narrower omero submodule first can leave omero.model partly
initialised for every module collected after it.
"""

try:
    import omero.gateway  # noqa: F401
except ImportError:
    # The parser tests need no OMERO libraries at all.
    pass
