"""Editor backends (Strategy pattern).

`EditorBackend` is the interface the pipeline drives; `KateBackend` (isolated
minimal Kate) and `VSCodeBackend` (a portrait VS Code window on the user's real
profile) are the concrete backends. The abstraction keeps lesson orchestration
editor-agnostic; `--editor` selects one at launch.
"""
from .backend import EditorBackend
from .kate_backend import KateBackend
from .vscode_backend import VSCodeBackend

__all__ = ["EditorBackend", "KateBackend", "VSCodeBackend"]
