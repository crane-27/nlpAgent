"""Local mock of the academic endpoints used by the full-flow test.

The mock is deliberately HTTP-based (not an injected provider fake) so the
test exercises the real providers, rate limiters, HTTP client, cache, MCP
stdio server and evidence/writer services together.  It binds to 127.0.0.1 and
is only used with ``CITEAGENT_ALLOW_LOOPBACK=1``.
"""

from __future__ import annotations

import json
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any
from urllib.parse import parse_qs, urlsplit

FIXTURES = Path(__file__).resolve().parent
PDF_BYTES = (FIXTURES / "tiny_paper.pdf").read_bytes()

TARGET_DOI = "10.1000/target"
CITING_DOI = "10.1000/citing"


def _author(port: int) -> dict[str, Any]:
    return {
        "id": "https://openalex.org/A1",
        "orcid": "https://orcid.org/0000-0002-1825-0097",
        "display_name": "Ada Lovelace",
        "display_name_alternatives": ["A. Lovelace"],
        "works_count": 10,
        "cited_by_count": 100,
        "summary_stats": {"h_index": 5},
        "affiliations": [{"institution": {"display_name": "Analytical Engine Lab"}}],
        "last_known_institutions": [{"display_name": "Analytical Engine Lab"}],
        "homepage_url": "https://ada.example",
        "ids": {
            "openalex": "https://openalex.org/A1",
            "orcid": "https://orcid.org/0000-0002-1825-0097",
        },
    }


def _work(port: int) -> dict[str, Any]:
    return {
        "id": "https://openalex.org/W1",
        "doi": "https://doi.org/10.1000/target",
        "title": "A Study of Test Methods",
        "display_name": "A Study of Test Methods",
        "publication_year": 2020,
        "publication_date": "2020-01-01",
        "cited_by_count": 10,
        "referenced_works_count": 5,
        "ids": {
            "openalex": "https://openalex.org/W1",
            "doi": "https://doi.org/10.1000/target",
        },
        "authorships": [
            {
                "author_position": "first",
                "author": {
                    "id": "https://openalex.org/A1",
                    "display_name": "Ada Lovelace",
                },
                "institutions": [{"display_name": "Analytical Engine Lab"}],
            }
        ],
        "abstract_inverted_index": {
            "A": [0],
            "study": [1],
            "of": [2],
            "test": [3],
            "methods": [4],
        },
        "primary_location": {
            "landing_page_url": "https://example.test/target",
            "pdf_url": f"http://127.0.0.1:{port}/pdf/target.pdf",
            "version": "publishedVersion",
            "source": {"display_name": "TestConf"},
        },
        "locations": [
            {
                "landing_page_url": "https://example.test/target",
                "pdf_url": f"http://127.0.0.1:{port}/pdf/target.pdf",
                "version": "publishedVersion",
            }
        ],
    }


def _s2_author() -> dict[str, Any]:
    return {
        "authorId": "s2a1",
        "name": "Ada Lovelace",
        "aliases": ["A. Lovelace"],
        "affiliations": ["Analytical Engine Lab"],
        "homepage": "https://ada.example",
        "paperCount": 10,
        "citationCount": 100,
        "hIndex": 5,
        "externalIds": {"ORCID": "0000-0002-1825-0097"},
    }


def _s2_paper(port: int) -> dict[str, Any]:
    return {
        "paperId": "s2target",
        "externalIds": {"DOI": TARGET_DOI},
        "title": "A Study of Test Methods",
        "abstract": "A study of test methods.",
        "year": 2020,
        "venue": "TestConf",
        "citationCount": 10,
        "referenceCount": 5,
        "authors": [{"authorId": "s2a1", "name": "Ada Lovelace"}],
        "openAccessPdf": {"url": f"http://127.0.0.1:{port}/pdf/target.pdf"},
    }


def _s2_citing(port: int) -> dict[str, Any]:
    return {
        "paperId": "s2citing",
        "externalIds": {"DOI": CITING_DOI},
        "title": "A Citing Paper",
        "abstract": "We adopt the proposed method in our pipeline.",
        "year": 2024,
        "venue": "TestConf",
        "citationCount": 3,
        "referenceCount": 20,
        "authors": [{"authorId": "s2a2", "name": "Citing Author"}],
        "openAccessPdf": {"url": f"http://127.0.0.1:{port}/pdf/citing.pdf"},
    }


def _openalex_citing(port: int) -> dict[str, Any]:
    return {
        "id": "https://openalex.org/W2",
        "doi": "https://doi.org/" + CITING_DOI,
        "title": "A Citing Paper",
        "display_name": "A Citing Paper",
        "publication_year": 2024,
        "publication_date": "2024-01-01",
        "cited_by_count": 3,
        "referenced_works_count": 20,
        "ids": {
            "openalex": "https://openalex.org/W2",
            "doi": "https://doi.org/" + CITING_DOI,
        },
        "authorships": [
            {
                "author_position": "first",
                "author": {
                    "id": "https://openalex.org/A2",
                    "display_name": "Citing Author",
                },
                "institutions": [],
            }
        ],
        "abstract_inverted_index": {
            "We": [0],
            "adopt": [1],
            "the": [2],
            "proposed": [3],
            "method": [4],
            "in": [5],
            "our": [6],
            "pipeline": [7],
        },
        "primary_location": {
            "landing_page_url": "https://example.test/citing",
            "pdf_url": f"http://127.0.0.1:{port}/pdf/citing.pdf",
            "version": "publishedVersion",
            "source": {"display_name": "TestConf"},
        },
        "locations": [
            {
                "landing_page_url": "https://example.test/citing",
                "pdf_url": f"http://127.0.0.1:{port}/pdf/citing.pdf",
                "version": "publishedVersion",
            }
        ],
    }


def _citations(port: int) -> dict[str, Any]:
    return {
        "data": [
            {
                "citingPaper": _s2_citing(port),
                "contexts": ["We adopt the proposed method in our pipeline."],
                "intents": ["methodology"],
                "isInfluential": True,
            }
        ],
        "total": 1,
        "next": None,
    }


class _Handler(BaseHTTPRequestHandler):
    def log_message(self, format: str, *args: Any) -> None:  # noqa: A003
        return

    def _json(self, payload: Any, status: int = 200) -> None:
        body = json.dumps(payload, ensure_ascii=False).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def _pdf(self) -> None:
        self.send_response(200)
        self.send_header("Content-Type", "application/pdf")
        self.send_header("Content-Length", str(len(PDF_BYTES)))
        self.end_headers()
        self.wfile.write(PDF_BYTES)

    def do_GET(self) -> None:  # noqa: N802
        parsed = urlsplit(self.path)
        path = parsed.path
        query = parse_qs(parsed.query)
        payloads = self.server.payloads  # type: ignore[attr-defined]
        port = self.server.mock_port  # type: ignore[attr-defined]
        self.server.requests.append(path)  # type: ignore[attr-defined]

        if path.startswith("/pdf/"):
            self._pdf()
            return

        if path == "/s2/author/search":
            self._json({"data": [_s2_author()], "total": 1})
            return
        if path.startswith("/s2/author/"):
            if path.endswith("/papers"):
                self._json({"data": [_s2_paper(port)], "total": 1})
            else:
                self._json(_s2_author())
            return
        if path == "/s2/paper/search":
            self._json({"data": [_s2_paper(port)], "total": 1})
            return
        if path.startswith("/s2/paper/"):
            if path.endswith("/citations"):
                self._json(_citations(port))
            elif "citing" in path.lower():
                self._json(_s2_citing(port))
            else:
                self._json(_s2_paper(port))
            return

        if path == "/openalex/authors":
            self._json({"results": [_author(port)], "meta": {"count": 1}})
            return
        if path.startswith("/openalex/authors/"):
            self._json(_author(port))
            return
        if path == "/openalex/works":
            filter_value = (query.get("filter") or [""])[0]
            if "cites:" in filter_value:
                self._json(
                    {
                        "results": [_openalex_citing(port)],
                        "meta": {"count": 1, "next_cursor": None},
                    }
                )
            else:
                self._json({"results": [_work(port)], "meta": {"count": 1}})
            return
        if path.startswith("/openalex/works/"):
            if CITING_DOI in path or "10.1000%2Fciting" in path:
                self._json(_openalex_citing(port))
            else:
                self._json(_work(port))
            return
        if path == "/arxiv":
            body = b"""<?xml version="1.0" encoding="UTF-8"?>
<feed xmlns="http://www.w3.org/2005/Atom" xmlns:arxiv="http://arxiv.org/schemas/atom">
  <entry>
    <id>http://arxiv.org/abs/1706.03762v7</id>
    <title>A Study of Test Methods</title>
    <summary>Test abstract.</summary>
    <published>2020-01-01T00:00:00Z</published>
    <author><name>Ada Lovelace</name></author>
    <link title="pdf" href="http://127.0.0.1:%d/pdf/arxiv.pdf" rel="related" type="application/pdf"/>
  </entry>
</feed>""" % port
            self.send_response(200)
            self.send_header("Content-Type", "application/atom+xml")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)
            return

        self._json({"error": "not found", "path": path}, status=404)


class MockAcademicServer:
    def __init__(self) -> None:
        self.httpd = ThreadingHTTPServer(("127.0.0.1", 0), _Handler)
        self.httpd.daemon_threads = True
        self.port = int(self.httpd.server_address[1])
        self.httpd.mock_port = self.port
        self.httpd.payloads = {}
        self.httpd.requests: list[str] = []
        self.thread = threading.Thread(target=self.httpd.serve_forever, daemon=True)
        self.thread.start()

    @property
    def s2_base_url(self) -> str:
        return f"http://127.0.0.1:{self.port}/s2"

    @property
    def openalex_base_url(self) -> str:
        return f"http://127.0.0.1:{self.port}/openalex"

    @property
    def arxiv_api_url(self) -> str:
        return f"http://127.0.0.1:{self.port}/arxiv"

    @property
    def requests(self) -> list[str]:
        return self.httpd.requests  # type: ignore[attr-defined]

    def close(self) -> None:
        self.httpd.shutdown()
        self.httpd.server_close()
        self.thread.join(timeout=5)
