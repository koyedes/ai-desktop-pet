"""Character-specific memory sources and explicit local imports."""
from .base import MemorySource
from .registry import build_memory_source

__all__ = ["MemorySource", "build_memory_source"]
