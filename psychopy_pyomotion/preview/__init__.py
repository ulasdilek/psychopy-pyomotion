"""In-dialog MoCap information and preview (V2 SRS).

Everything here except :mod:`canvas` and :mod:`panel` is pure Python (no wx),
so it can be tested without a GUI (NFR-106):

* :mod:`window`  - the experiment window described for the runtime (AD-10)
* :mod:`values`  - preview values and the restricted evaluator (AD-15)
* :mod:`source`  - which MoCap data the preview shows (AD-13)
* :mod:`info`    - file information and the parse cache (AD-16)
* :mod:`scene`   - one frame as it will appear, built with the runtime (AD-10)

:mod:`canvas` paints a scene with wx (AD-11) and :mod:`panel` puts the side
panel into the Builder component dialog (AD-12).
"""
