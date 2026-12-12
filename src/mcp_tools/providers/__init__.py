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
from .unpaywall import CoreProvider, UnpaywallProvider

__all__ = [
    "ArxivProvider",
    "CoreProvider",
    "DefaultProviderBundle",
    "OpenAlexProvider",
    "ProviderBase",
    "SemanticScholarProvider",
    "UnpaywallProvider",
    "attach_usage",
    "build_paper_record",
    "choose_paper_id",
    "extract_usage",
    "merge_usage",
    "reconstruct_abstract",
]
