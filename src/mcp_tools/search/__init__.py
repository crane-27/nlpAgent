"""Search-layer services (scholar metadata, works, papers and citations)."""

from .citations import CitationServiceImpl
from .scholars import ScholarServiceImpl

__all__ = ["CitationServiceImpl", "ScholarServiceImpl"]
