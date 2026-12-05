"""Academic API providers used by the search services."""

from .arxiv import ArxivProvider
from .base import (
    ProviderBase,
    attach_usage,
    build_paper_record,
    choose_paper_id,
    extract_usage,
    merge_usage,
    reconstruct_abstract,
)
from .bundle import DefaultProviderBundle
from .openalex import OpenAlexProvider
from .semantic_scholar import SemanticScholarProvider

__all__ = [
    "ArxivProvider",
    "DefaultProviderBundle",
    "OpenAlexProvider",
    "ProviderBase",
    "SemanticScholarProvider",
    "attach_usage",
    "build_paper_record",
    "choose_paper_id",
    "extract_usage",
    "merge_usage",
    "reconstruct_abstract",
]
