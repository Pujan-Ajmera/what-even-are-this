"""Safety primitives: path confinement, command screening, human approvals."""

from .path_guard import PathEscapeError, PathGuard, is_inside

__all__ = ["PathGuard", "PathEscapeError", "is_inside"]
