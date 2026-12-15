"""Discover scholars through faculty directories and DBLP. Defaults to SJTU CS."""

from __future__ import annotations

import argparse
import asyncio
import json
import re
from html.parser import HTMLParser
from pathlib import Path
from urllib.parse import parse_qsl, urlencode, urljoin, urlsplit

from .mcp_tools.http import HttpxTransport
from .core.errors import CiteAgentError


DIRECTORY = "https://cs.sjtu.edu.cn/cse/Faculty.aspx"
DBLP_ENDPOINT = "https://sparql.dblp.org/sparql"
AFFILIATION = "Shanghai Jiao Tong University"
DEPARTMENTS = ("department of computer science", "school of computer science")
QUERY = re.compile(r"(?:上海交通大学|交大)计算机(?:科学与工程系|学院|系)?\s*(?P<name>[\u3400-\u9fff]{2,5})")


class ProfileHtml(HTMLParser):
    def __init__(self, html: str):
        super().__init__()
        self.links: list[tuple[str, str]] = []
        self.headings: list[str] = []
        self.bold: list[str] = []
        self.text = []
        self._tags: dict[str, list[str]] = {}
        self._href = ""
        self.feed(html)

    def handle_starttag(self, tag, attrs):
        if tag in {"a", "h1", "h2", "b", "strong", "title"}:
            self._tags[tag] = []
        if tag == "a":
            self._href = dict(attrs).get("href") or ""

    def handle_data(self, data):
        self.text.append(data)
        for parts in self._tags.values():
            parts.append(data)

    def handle_endtag(self, tag):
        if tag not in self._tags:
            return
        value = " ".join("".join(self._tags.pop(tag)).split())
        if tag == "a" and self._href:
            self.links.append((self._href, value))
        elif tag in {"h1", "h2", "title"} and value:
            self.headings.append(value)
        elif tag in {"b", "strong"} and value:
            self.bold.append(value)


def fetch(url: str, accept: str = "text/html") -> str:
    if urlsplit(url).scheme != "https":
        raise ValueError("身份来源需要 HTTPS")
    try:
        response = asyncio.run(HttpxTransport(timeout_s=15).request(
            "GET", url, params=dict(parse_qsl(urlsplit(url).query)),
            headers={"Accept": accept}, max_bytes=4_000_000
        ))
    except CiteAgentError as exc:
        raise ValueError(str(exc)) from exc
    host = urlsplit(url).hostname or ""
    destination = urlsplit(response.url)
    campus = re.search(r"(?:^|\.)([a-z0-9-]+\.(?:edu(?:\.[a-z]{2})?|ac\.[a-z]{2}))$", host)
    same_site = destination.hostname == host or (
        campus and (destination.hostname or "").endswith("." + campus[1])
    )
    if not same_site or destination.scheme != "https":
        raise ValueError(f"身份来源跳转到其他域名或协议 {response.url}")
    if response.status_code != 200:
        raise ValueError(f"{urlsplit(url).hostname} HTTP {response.status_code}")
    return response.content.decode("utf-8-sig")


def dblp(query: str) -> list[dict[str, str]]:
    query = "PREFIX dblp: <https://dblp.org/rdf/schema#> " + query
    url = f"{DBLP_ENDPOINT}?{urlencode({'query': query})}"
    result = json.loads(fetch(url, "application/sparql-results+json"))
    try:
        return [
            {key: field["value"] for key, field in row.items()}
            for row in result["results"]["bindings"]
        ]
    except (KeyError, TypeError, AttributeError) as exc:
        raise ValueError("DBLP 响应格式异常") from exc


def title_key(text: str) -> str:
    return " ".join(re.findall(r"\w+", text.casefold()))


def publication_doi(url: str) -> str | None:
    parsed = urlsplit(url)
    path = parsed.path.strip("/").lower()
    if parsed.hostname == "doi.org" and re.fullmatch(r"10\.\d{4,9}/\S+", path):
        return path
    if parsed.hostname == "arxiv.org":
        match = re.fullmatch(r"(?:abs|pdf)/(\d{4}\.\d{4,5})(?:v\d+)?(?:\.pdf)?", path)
        if match:
            return f"10.48550/arxiv.{match[1]}"
    if parsed.hostname == "aclanthology.org":
        paper = path.removesuffix(".pdf")
        if re.fullmatch(r"\d{4}\.[a-z0-9-]+\.\d+", paper):
            return f"10.18653/v1/{paper}"
    return None


DEFAULT_DIRECTORY = {
    "url": DIRECTORY, "institution": AFFILIATION, "departments": DEPARTMENTS,
    "aliases": ["交大计算机", "上海交通大学", "上海交大", "上海交通大学计算机学院", "SJTU"],
}


def directory_profiles(name, source):
    url = source["url"]
    directory = ProfileHtml(fetch(url))
    return {
        urljoin(url, href) for href, label in directory.links
        if title_key(label).replace(" ", "") == title_key(name).replace(" ", "")
        and urlsplit(urljoin(url, href)).hostname == urlsplit(url).hostname
        and urlsplit(urljoin(url, href)).scheme == "https"
        and not href.startswith("#")
    }


def find_person(name, institution, departments):
    filters = [f'STRSTARTS(CONCAT(?lower, ","), {json.dumps(institution.lower() + ",")})']
    if departments:
        conditions = [f"CONTAINS(?lower, {json.dumps(d.lower())})" for d in departments]
        filters.append("(" + " || ".join(conditions) + ")")
    return dblp(f"""
        SELECT DISTINCT ?person ?affiliation ?orcid WHERE {{
          ?person dblp:creatorName {json.dumps(name)} ; dblp:primaryAffiliation ?affiliation .
          BIND(LCASE(STR(?affiliation)) AS ?lower)
          FILTER({" && ".join(filters)})
          OPTIONAL {{ ?person dblp:orcid ?orcid }}
        }} ORDER BY ?person LIMIT 2
    """)


def discover_campus(name, affiliation):
    """Use DBLP's indexed university homepages beyond the configured directories."""
    rows = dblp(f"""
        SELECT DISTINCT ?person ?institution ?url WHERE {{
          ?person dblp:creatorName {json.dumps(name)} ;
                  dblp:primaryAffiliation ?institution ; dblp:homepage ?url .
        }} LIMIT 51
    """)
    if len(rows) >= 51:
        raise ValueError("DBLP 主页候选超过上限，请补充机构信息")
    profiles = []
    for row in rows:
        institution = row["institution"].split(",")[0].strip()
        if affiliation and title_key(affiliation) != title_key(institution):
            continue
        parsed = urlsplit(row["url"])
        if not re.search(r"\.(?:edu(?:\.[a-z]{2})?|ac\.[a-z]{2})$", parsed.hostname or ""):
            continue
        if parsed.scheme not in {"http", "https"} or not institution:
            continue
        profiles.append(({"url": DBLP_ENDPOINT, "institution": institution,
                          "person": row["person"]}, parsed._replace(scheme="https").geturl()))
    return profiles


def verify_profile(query, requested, source, official):
    profile = ProfileHtml(fetch(official))
    links = {
        urljoin(official, href) for href, label in profile.links
        if urlsplit(urljoin(official, href)).scheme == "https"
        and ((urlsplit(href).hostname or "").endswith(".github.io")
             or label.casefold().strip(" []") in {"个人主页", "个人网站", "homepage", "personal website", "personal homepage"})
    }
    if len(links) > 1:
        raise ValueError("学校个人页存在多个可能的研究主页")
    homepage = next(iter(links), official)
    research = ProfileHtml(fetch(homepage)) if links else profile
    names = set()
    for heading in research.headings:
        label = heading.replace(requested, "").strip(" ()（）-｜|,，")
        if re.fullmatch(r"[A-Za-z]+(?:[ '-][A-Za-z]+){1,4}", label):
            names.add(label)
    if requested.isascii():
        name = requested
    elif len(names) == 1:
        name = names.pop()
    else:
        raise ValueError("研究主页缺少唯一英文姓名")
    institution = source["institution"]
    if source.get("person"):
        content = title_key(" ".join(profile.text))
        if title_key(name) not in content or title_key(institution) not in content:
            raise ValueError("校方页面未能确认 DBLP 姓名和机构")
    departments = source.get("departments", [])
    candidates = find_person(name, institution, departments)
    if len(candidates) != 1:
        raise ValueError("DBLP 姓名和机构未得到唯一候选")
    candidate = candidates[0]
    person = candidate["person"]
    if source.get("person", person) != person:
        raise ValueError("DBLP 主页和作者记录冲突")
    orcid = candidate.get("orcid", "").removeprefix("https://orcid.org/")
    if not re.fullmatch(r"https://dblp\.org/pid/[\w/-]+", person) or not re.fullmatch(r"\d{4}-\d{4}-\d{4}-\d{3}[\dX]", orcid):
        raise ValueError("DBLP 匹配记录缺少可用的作者标识")
    publications = dblp(f"""
        SELECT DISTINCT ?paper ?title ?doi WHERE {{
          ?paper dblp:authoredBy <{person}> ; dblp:title ?title .
          OPTIONAL {{ ?paper dblp:doi ?doi }}
        }} ORDER BY ?paper LIMIT 500
    """)
    homepage_titles = {title_key(title) for title in research.bold + research.text if len(title) >= 15}
    homepage_text = " " + title_key(" ".join(research.text)) + " "
    homepage_dois = {doi: href for href, _ in research.links if (doi := publication_doi(href))}
    shared = {}
    for paper in publications:
        title = title_key(paper["title"])
        doi = publication_doi(paper.get("doi", ""))
        if doi in homepage_dois:
            shared[title] = {**paper, "matched_by": "doi", "homepage_link": homepage_dois[doi]}
        elif (title in homepage_titles or (len(title) >= 30 and f" {title} " in homepage_text)) and title not in shared:
            shared[title] = {**paper, "matched_by": "title"}
    if len(shared) < 2:
        raise ValueError("学校链接的研究主页与 DBLP 缺少至少两篇标题或 DOI 一致的论文")

    scholar = {"name": name, "aliases": [requested] if requested != name else [], "affiliation": institution,
               "homepage": official, "orcid": orcid}
    trace = {"query": query, "official_directory": source["url"], "official_profile": official,
             "research_homepage": homepage, "dblp_endpoint": DBLP_ENDPOINT,
             "dblp_candidate_scope": {"name": name, "institution": institution, "departments": departments},
             "dblp_candidates": candidates, "selected_candidate": candidate, "shared_publications": list(shared.values()),
             "publication_titles": sorted({title_key(p["title"]) for p in publications}),
             "publications": publications}
    return scholar, trace


def resolve(query: str, directories=None, affiliation=None) -> tuple[dict, dict]:
    sources = directories if directories is not None else [DEFAULT_DIRECTORY]
    name = query.strip()
    match = QUERY.fullmatch(name)
    if match:
        name = match["name"]
        affiliation = affiliation or AFFILIATION
    for source in sources:
        for alias in [source["institution"], *source.get("aliases", [])]:
            if name.casefold().startswith(alias.casefold() + " "):
                name = name[len(alias):].strip()
                affiliation = affiliation or source["institution"]
    profiles = []
    for source in sources:
        aliases = [source["institution"], *source.get("aliases", [])]
        if affiliation and affiliation.casefold() not in {alias.casefold() for alias in aliases}:
            continue
        for url in directory_profiles(name, source):
            profiles.append((source, url))
    if not profiles and directories is None and len(name.split()) > 1 and name.isascii():
        profiles = discover_campus(name, affiliation)
    if len(profiles) != 1:
        raise ValueError(f"校方名录精确匹配 {len(profiles)} 条，需更多线索。"
                         + " ".join(url for _, url in profiles[:8]))
    source, official = profiles[0]
    scholar, trace = verify_profile(query, name, source, official)
    trace["directory_scope"] = [s["url"] for s in sources]
    return scholar, trace


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("query")
    parser.add_argument("--template", type=Path, default=Path("request.example.json"))
    parser.add_argument("--output-dir", type=Path, required=True)
    args = parser.parse_args()
    try:
        request = json.loads(args.template.read_text(encoding="utf-8"))
        scholar, trace = resolve(args.query)
        request["scholar"] = scholar
        args.output_dir.mkdir(parents=True, exist_ok=True)
        for name, payload in (("request.json", request), ("resolution.json", trace)):
            (args.output_dir / name).write_text(json.dumps(payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    except (OSError, ValueError) as error:
        parser.exit(1, f"无法自动消歧。{error}\n")


if __name__ == "__main__":
    main()
