"""Tool package. Importing it registers every tool exactly once.

Groups:
  files.py    list_dir, read_file, write_file, edit_file, delete_file,
              search_files, find_files
  exec.py     run_command
  web.py      web_search, fetch_url, browser_task
  planning.py update_plan, mark_task, write_artifact, read_artifact
  misc.py     ask_user, save_memory
"""

from . import exec as _exec  # noqa: F401
from . import files as _files  # noqa: F401
from . import misc as _misc  # noqa: F401
from . import planning as _planning  # noqa: F401
from . import web as _web  # noqa: F401
from .registry import (  # noqa: F401
    ToolContext,
    ToolSpec,
    commit_change,
    registry,
    validate_args,
)

ALL_TOOLS = registry.names()

__all__ = ["registry", "ToolContext", "ToolSpec", "commit_change", "validate_args", "ALL_TOOLS"]
