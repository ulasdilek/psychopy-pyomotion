"""Components subpackage.

BiologicalMotionComponent requires PsychoPy and is imported lazily to allow
the runtime module (PyoMotionStim) to be used independently in tests.
"""


def __getattr__(name):
    if name == "BiologicalMotionComponent":
        from .PyoMotion import BiologicalMotionComponent
        return BiologicalMotionComponent
    raise AttributeError(f"module {__name__!r} has no attribute {name!r}")


__all__ = ["BiologicalMotionComponent"]
