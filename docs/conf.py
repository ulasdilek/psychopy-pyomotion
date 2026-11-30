"""Sphinx configuration for the PyoMotion documentation.

Build locally (from the repository root):

    pip install -e '.[docs]'
    sphinx-build -b html docs docs/_build/html

PsychoPy and wx are not needed: they are mocked for autodoc.
"""

from importlib.metadata import version as _version

project = "PyoMotion"
author = "ulasdilek"
copyright = "2026, ulasdilek"
release = _version("psychopy-pyomotion")
version = ".".join(release.split(".")[:2])

extensions = [
    "myst_parser",
    "sphinx.ext.autodoc",
    "sphinx.ext.autosummary",
    "sphinx.ext.napoleon",
    "sphinx.ext.viewcode",
    "sphinx.ext.intersphinx",
]

source_suffix = {".rst": "restructuredtext", ".md": "markdown"}
exclude_patterns = ["_build", "_scripts", "Thumbs.db", ".DS_Store"]
templates_path = []

# Markdown (MyST)
myst_enable_extensions = ["colon_fence", "deflist", "attrs_inline"]
myst_heading_anchors = 3

# API reference
autodoc_mock_imports = ["psychopy", "psychopy_app", "wx"]
autodoc_default_options = {"members": True, "show-inheritance": True}
autodoc_member_order = "bysource"
autodoc_typehints = "description"
autosummary_generate = False
napoleon_google_docstring = False
napoleon_numpy_docstring = True
intersphinx_mapping = {
    "python": ("https://docs.python.org/3", None),
    "numpy": ("https://numpy.org/doc/stable/", None),
}
nitpicky = False

# HTML
html_theme = "furo"
html_title = f"PyoMotion {release}"
html_static_path = ["_static"]
html_show_sourcelink = False
html_theme_options = {
    "source_repository": "https://github.com/ulasdilek/psychopy-pyomotion/",
    "source_branch": "main",
    "source_directory": "docs/",
    "footer_icons": [
        {
            "name": "GitHub",
            "url": "https://github.com/ulasdilek/psychopy-pyomotion",
            "html": "GitHub",
            "class": "",
        },
    ],
}
