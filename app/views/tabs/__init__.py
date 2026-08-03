"""Abas da janela principal, cada uma com seu .ui editável no Qt Designer."""
from .base import AppContext, TabBase
from .cleanup_tab import CleanupTab
from .dml_tab import DmlTab
from .select_tab import SelectTab

__all__ = ["AppContext", "TabBase", "CleanupTab", "DmlTab", "SelectTab"]
