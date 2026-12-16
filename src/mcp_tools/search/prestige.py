"""Scholar prestige, honors, and identity verification via free public APIs.

Combines:
1. OpenAlex author record (metrics, ORCID, affiliations) when ``author_id`` is given;
2. ORCID Public API (``https://pub.orcid.org/v3.0/{orcid}/...``) for scholar-verified
   homepage URLs, employments and distinctions;
3. Wikidata Action API (``https://www.wikidata.org/w/api.php``) for structured awards
   (P166: Nobel, Turing, Fields, IEEE/ACM/ACL/AAAI Fellow, etc.), academy memberships
   (P463: CAS, CAE, NAS, NAE, Royal Society, etc.), employers (P108) and homepage (P856);
4. Wikipedia REST Summary API for verifiable biographical provenance URLs and extracts.

Honors and memberships are only elevated to ``verified`` when identity match
confidence is ``high`` (ORCID exact match) or ``medium`` (name + affiliation /
academic occupation match).  Low-confidence matches are flagged with
``needs_disambiguation=True`` so downstream reporting never fabricates titles.
"""

from __future__ import annotations

import html as html_lib
import re
from typing import Any, Mapping
from urllib.parse import quote, urlsplit

from ...core.errors import InvalidArgument, CiteAgentError
from ..contracts import ProviderUsage
from ..envelope import ToolResult
from ..ids import canonical_author_id, normalize_title
from ..providers.base import clean_text, strip_orcid
from ..schemas import VerifyScholarPrestigeInput

COAUTHOR_CAVEAT_ZH = (
    "注意：某位知名学者出现在后续论文的共同作者或通讯作者名单中，只能说明其参与或指导了该论文，"
    "不能自动等同于该学者的个人显性评价。"
)

# Wikidata/Wikipedia may be slow or unreachable from some networks; fail fast.
_WIKI_TIMEOUT_S = 6.0

_LANDMARK_PATTERNS = (
    r"\bnobel\b",
    r"\bturing award\b",
    r"\bfields medal\b",
    r"\babel prize\b",
    r"\bwolf prize\b",
    r"\bmacarthur\b",
    r"诺贝尔",
    r"图灵奖",
    r"菲尔兹奖",
)

_ACADEMY_PATTERNS = (
    r"national academy of sciences",
    r"national academy of engineering",
    r"national academy of medicine",
    r"chinese academy of sciences",
    r"chinese academy of engineering",
    r"royal society",
    r"academia europaea",
    r"american academy of arts and sciences",
    r"french academy of sciences",
    r"中国科学院院士",
    r"中国工程院院士",
    r"外籍院士",
    r"\bacademician\b",
)

_FELLOW_PATTERNS = (
    r"\bieee\s+(?:life\s+)?fellow\b",
    r"\bfellow\s+of\s+the\s+ieee\b",
    r"\bacm\s+fellow\b",
    r"\bfellow\s+of\s+the\s+(?:acm|association\s+for\s+computing\s+machinery)\b",
    r"\bacl\s+fellow\b",
    r"\bfellow\s+of\s+the\s+(?:acl|association\s+for\s+computational\s+linguistics)\b",
    r"\baaai\s+fellow\b",
    r"\bfellow\s+of\s+(?:the\s+)?aaai\b",
    r"\bisca\s+fellow\b",
    r"\bfellow\s+of\s+(?:the\s+)?isca\b",
    r"\biapr\s+fellow\b",
    r"\bsiam\s+fellow\b",
    r"\baps\s+fellow\b",
    r"\baaas\s+fellow\b",
    r"\bccf\s+fellow\b",
    r"ccf\s*会士",
    r"ieee\s*会士",
    r"acm\s*会士",
    r"\bfellow\s+of\b",
    r"会士",
)

_NATIONAL_HONOR_PATTERNS = (
    r"国家杰出青年科学基金",
    r"国家杰青",
    r"distinguished\s+young\s+scholars",
    r"长江学者",
    r"changjiang\s+scholar",
    r"sloan\s+research\s+fellow",
    r"nsf\s+career\s+award",
    r"test\s+of\s+time\s+award",
    r"best\s+paper\s+award",
)

_ACADEMIC_KEYWORDS = (
    "professor",
    "researcher",
    "scientist",
    "computer",
    "engineer",
    "linguist",
    "mathematician",
    "physicist",
    "academic",
    "university",
    "institute",
    "scholar",
    "artificial intelligence",
    "machine learning",
    "natural language",
    "speech",
    "教授",
    "研究员",
    "科学家",
    "院士",
    "学者",
)

_TOP_INSTITUTIONS = (
    "massachusetts institute of technology",
    "stanford university",
    "carnegie mellon university",
    "university of california, berkeley",
    "uc berkeley",
    "harvard university",
    "university of oxford",
    "university of cambridge",
    "eth zurich",
    "princeton university",
    "caltech",
    "tsinghua university",
    "peking university",
    "shanghai jiao tong university",
    "chinese university of hong kong",
    "zhejiang university",
    "fudan university",
    "nanjing university",
    "university of science and technology of china",
    "national university of singapore",
    "nanyang technological university",
    "google",
    "deepmind",
    "openai",
    "meta ai",
    "microsoft research",
    "allen institute",
    "bytedance",
    "alibaba",
    "tencent",
)


def _match_patterns(text: str, patterns: tuple[str, ...]) -> bool:
    lowered = text.lower()
    return any(re.search(pattern, lowered) for pattern in patterns)


def classify_honor_category(label: str) -> str:
    if _match_patterns(label, _LANDMARK_PATTERNS):
        return "landmark_award"
    if _match_patterns(label, _ACADEMY_PATTERNS):
        return "academy_fellow"
    if _match_patterns(label, _FELLOW_PATTERNS):
        return "society_fellow"
    return "other_honor"


def _claim_qids(claims: Mapping[str, Any], prop: str) -> list[str]:
    qids: list[str] = []
    for statement in claims.get(prop) or []:
        if not isinstance(statement, Mapping):
            continue
        mainsnak = statement.get("mainsnak")
        if not isinstance(mainsnak, Mapping):
            continue
        datavalue = mainsnak.get("datavalue")
        if not isinstance(datavalue, Mapping):
            continue
        value = datavalue.get("value")
        if isinstance(value, Mapping):
            qid = value.get("id")
            if isinstance(qid, str) and qid.startswith("Q") and qid not in qids:
                qids.append(qid)
    return qids


def _claim_strings(claims: Mapping[str, Any], prop: str) -> list[str]:
    values: list[str] = []
    for statement in claims.get(prop) or []:
        if not isinstance(statement, Mapping):
            continue
        mainsnak = statement.get("mainsnak")
        if not isinstance(mainsnak, Mapping):
            continue
        datavalue = mainsnak.get("datavalue")
        if not isinstance(datavalue, Mapping):
            continue
        value = datavalue.get("value")
        if isinstance(value, str) and value.strip() and value.strip() not in values:
            values.append(value.strip())
    return values


def _entity_label(entity: Mapping[str, Any]) -> str | None:
    labels = entity.get("labels")
    if not isinstance(labels, Mapping):
        return None
    for lang in ("en", "zh", "zh-hans"):
        entry = labels.get(lang)
        if isinstance(entry, Mapping) and entry.get("value"):
            return str(entry["value"]).strip()
    for entry in labels.values():
        if isinstance(entry, Mapping) and entry.get("value"):
            return str(entry["value"]).strip()
    return None


def _entity_description(entity: Mapping[str, Any]) -> str:
    descriptions = entity.get("descriptions")
    if not isinstance(descriptions, Mapping):
        return ""
    parts: list[str] = []
    for lang in ("en", "zh", "zh-hans"):
        entry = descriptions.get(lang)
        if isinstance(entry, Mapping) and entry.get("value"):
            parts.append(str(entry["value"]).strip())
    return " ".join(parts)


def _affiliation_overlap(wanted: list[str], candidate_affs: list[str]) -> bool:
    norm_wanted = [normalize_title(item) for item in wanted if normalize_title(item)]
    norm_cands = [normalize_title(item) for item in candidate_affs if normalize_title(item)]
    if not norm_wanted or not norm_cands:
        return False
    for left in norm_wanted:
        left_tokens = set(left.split())
        for right in norm_cands:
            if left in right or right in left:
                return True
            right_tokens = set(right.split())
            if len(left_tokens & right_tokens) >= 2:
                return True
    return False


def _has_top_institution(affiliations: list[str]) -> bool:
    for aff in affiliations:
        lowered = aff.lower()
        if any(inst in lowered for inst in _TOP_INSTITUTIONS):
            return True
    return False


def _extract_honors_from_text(
    text: str,
    source_url: str,
    *,
    source: str = "wikipedia",
) -> list[dict[str, str]]:
    """Extract only explicit, unambiguous honor/fellowship phrases from verified bio text."""
    if not text:
        return []
    found: list[dict[str, str]] = []
    seen: set[str] = set()
    patterns: list[tuple[str, str, str | None]] = [
        (r"(Nobel Prize(?:\s+in\s+[A-Za-z\s]{3,32})?)", "landmark_award", None),
        (r"(Turing Award|图灵奖)", "landmark_award", None),
        (r"(Fields Medal|菲尔兹奖)", "landmark_award", None),
        (r"(Abel Prize|Wolf Prize)", "landmark_award", None),
        (r"(IEEE\s+Life\s+Fellow)", "society_fellow", "IEEE Life Fellow"),
        (r"(IEEE\s+Fellow|Fellow\s+of\s+the\s+IEEE|IEEE\s*会士)", "society_fellow", "IEEE Fellow"),
        (
            r"(ACM\s+Fellow|Fellow\s+of\s+the\s+(?:ACM|Association\s+for\s+Computing\s+Machinery)|ACM\s*会士)",
            "society_fellow",
            "ACM Fellow",
        ),
        (
            r"(ACL\s+Fellow|Fellow\s+of\s+the\s+(?:ACL|Association\s+for\s+Computational\s+Linguistics))",
            "society_fellow",
            "ACL Fellow",
        ),
        (r"(AAAI\s+Fellow|Fellow\s+of\s+(?:the\s+)?AAAI)", "society_fellow", "AAAI Fellow"),
        (r"(ISCA\s+Fellow|Fellow\s+of\s+(?:the\s+)?ISCA)", "society_fellow", "ISCA Fellow"),
        (r"(IAPR\s+Fellow|Fellow\s+of\s+(?:the\s+)?IAPR)", "society_fellow", "IAPR Fellow"),
        (r"(SIAM\s+Fellow|Fellow\s+of\s+(?:the\s+)?SIAM)", "society_fellow", "SIAM Fellow"),
        (r"(AAAS\s+Fellow|Fellow\s+of\s+(?:the\s+)?AAAS)", "society_fellow", "AAAS Fellow"),
        (r"(CCF\s+Fellow|CCF\s*会士|中国计算机学会会士)", "society_fellow", "CCF Fellow"),
        (
            r"(Member\s+of\s+the\s+National\s+Academy\s+of\s+(?:Sciences|Engineering|Medicine))",
            "academy_fellow",
            None,
        ),
        (r"(Fellow\s+of\s+the\s+Royal\s+Society)", "academy_fellow", "Fellow of the Royal Society"),
        (r"(Academia\s+Europaea)", "academy_fellow", "Member of Academia Europaea"),
        (r"(中国科学院(?:外籍)?院士)", "academy_fellow", None),
        (r"(中国工程院(?:外籍)?院士)", "academy_fellow", None),
        (
            r"(Chinese\s+Academy\s+of\s+(?:Sciences|Engineering))",
            "academy_fellow",
            None,
        ),
        (
            r"(国家杰出青年科学基金(?:获得者)?|国家杰青|National\s+Science\s+Fund\s+for\s+Distinguished\s+Young\s+Scholars)",
            "other_honor",
            "国家杰出青年科学基金获得者",
        ),
        (
            r"(长江学者(?:特聘教授|奖励计划)?|Changjiang\s+Scholar)",
            "other_honor",
            "长江学者",
        ),
        (r"(Sloan\s+Research\s+Fellow(?:ship)?)", "other_honor", "Sloan Research Fellow"),
    ]
    for regex, category, canonical in patterns:
        for match in re.finditer(regex, text, flags=re.IGNORECASE):
            label = canonical or clean_text(match.group(1))
            if not label:
                continue
            key = label.lower()
            if key in seen:
                continue
            seen.add(key)
            found.append(
                {
                    "label": label,
                    "category": category,
                    "source": source,
                    "evidence_url": source_url,
                }
            )
    return found


def _extract_honors_from_summary(summary: str, source_url: str) -> list[dict[str, str]]:
    """Backward-compatible wrapper for extracting honors from Wikipedia extracts."""
    return _extract_honors_from_text(summary, source_url, source="wikipedia")


def _extract_positions_from_text(text: str) -> list[str]:
    """Extract explicit academic faculty/leadership titles from verified bio text."""
    if not text:
        return []
    found: list[str] = []
    seen: set[str] = set()
    patterns = (
        (r"\b(Chair\s+Professor)\b", "Chair Professor"),
        (r"\b(Distinguished\s+Professor)\b", "Distinguished Professor"),
        (r"\b(Tenured\s+(?:Full\s+)?Professor|Full\s+Professor)\b", "Full Professor"),
        (r"\b(Associate\s+Professor)\b", "Associate Professor"),
        (r"\b(Assistant\s+Professor)\b", "Assistant Professor"),
        (r"\b(Professor)\b", "Professor"),
        (r"(讲席教授)", "讲席教授"),
        (r"(特聘教授)", "特聘教授"),
        (r"(长聘教授)", "长聘教授"),
        (r"(教授)", "教授"),
        (r"(研究员)", "研究员"),
    )
    for regex, label in patterns:
        if re.search(regex, text, flags=re.IGNORECASE):
            if label.lower() not in seen:
                seen.add(label.lower())
                found.append(label)
    # Prefer more specific rank over generic "Professor" / "教授"
    if len(found) > 1 and "Professor" in found and any("Professor" in x and x != "Professor" for x in found):
        found = [x for x in found if x != "Professor"]
    if len(found) > 1 and "教授" in found and any("教授" in x and x != "教授" for x in found):
        found = [x for x in found if x != "教授"]
    return found[:3]


def _html_to_plain_text(raw_bytes: bytes) -> str:
    text = raw_bytes.decode("utf-8", errors="ignore")
    text = re.sub(r"(?is)<(script|style|noscript|svg)[^>]*>.*?</\1>", " ", text)
    text = re.sub(r"(?s)<[^>]+>", " ", text)
    text = html_lib.unescape(text)
    text = re.sub(r"\s+", " ", text).strip()
    return text[:20000]


def _is_candidate_homepage(url: str) -> bool:
    try:
        parsed = urlsplit(url)
    except ValueError:
        return False
    if parsed.scheme not in {"http", "https"} or not parsed.hostname:
        return False
    host = parsed.hostname.lower()
    blocked_hosts = (
        "twitter.com",
        "x.com",
        "linkedin.com",
        "facebook.com",
        "instagram.com",
        "weibo.com",
        "scholar.google.",
        "orcid.org",
        "researchgate.net",
        "semanticscholar.org",
        "openalex.org",
        "dblp.org",
        "youtube.com",
    )
    return not any(b in host for b in blocked_hosts)


def _page_matches_scholar(page_text: str, name: str, affiliations: list[str]) -> bool:
    """Confirm a fetched homepage actually belongs to the target scholar."""
    if not page_text:
        return False
    low = page_text.lower()
    tokens = [tok for tok in re.split(r"[\s\-_,]+", (name or "").lower()) if len(tok) >= 2]
    if tokens:
        # Either the full name or all name parts (e.g. "kai" and "yu" / "zhizheng" and "wu")
        if name.lower() in low:
            return True
        if len(tokens) >= 2 and all(t in low for t in tokens):
            return True
    # Also accept if any affiliation string appears alongside at least the surname
    if tokens and affiliations:
        surname = tokens[-1]
        if surname in low and any(
            normalize_title(aff) and normalize_title(aff) in normalize_title(low)
            for aff in affiliations[:3]
        ):
            return True
    return False


class ScholarPrestigeVerifier:
    """Verify scholar honors, academy/society fellowships, and homepage URLs."""

    def __init__(self, runtime: Any, providers: Any) -> None:
        self.runtime = runtime
        self.providers = providers

    async def verify(self, payload: VerifyScholarPrestigeInput) -> ToolResult:
        config = getattr(self.runtime, "config", None)
        prestige_enabled = bool(getattr(config, "prestige_enabled", True))
        name = clean_text(payload.name) or ""
        orcid = strip_orcid(payload.orcid)
        author_id: str | None = None
        affiliations: list[str] = []
        if payload.affiliation:
            cleaned_aff = clean_text(payload.affiliation)
            if cleaned_aff:
                affiliations.append(cleaned_aff)

        openalex_metrics: dict[str, Any] = {}
        verification_sources: list[str] = []
        evidence_urls: list[str] = []
        warnings: list[str] = []
        usage: list[ProviderUsage] = []
        homepage: str | None = None

        # 1. OpenAlex lookup when author_id is supplied (or resolves ORCID/affiliations)
        if payload.author_id:
            try:
                author_id = canonical_author_id(payload.author_id)
                resp = await self.providers.get_author(author_id)
                usage.extend(resp.usage)
                data = resp.data if isinstance(resp.data, Mapping) else {}
                verification_sources.append("openalex")
                if data.get("name") and name and normalize_title(name) != normalize_title(data["name"]):
                    raise InvalidArgument("作者 ID 与姓名不一致")
                if data.get("orcid"):
                    orcid = strip_orcid(data["orcid"])
                if not name and data.get("name"):
                    name = str(data["name"])
                if not orcid and data.get("orcid"):
                    orcid = strip_orcid(data.get("orcid"))
                for aff in data.get("affiliations") or []:
                    cleaned = clean_text(aff)
                    if cleaned and cleaned not in affiliations:
                        affiliations.append(cleaned)
                if not homepage and data.get("homepage"):
                    homepage = clean_text(data.get("homepage"))
                openalex_metrics = {
                    "h_index": data.get("h_index"),
                    "cited_by_count": data.get("cited_by_count"),
                    "works_count": data.get("works_count"),
                }
                if author_id.startswith("openalex:"):
                    oa_code = author_id.split(":", 1)[1]
                    evidence_urls.append(f"https://openalex.org/{oa_code}")
            except InvalidArgument:
                raise
            except CiteAgentError as exc:
                warnings.append(f"OpenAlex author lookup failed: {exc.message}")

        honors: list[dict[str, str]] = []
        memberships: list[dict[str, str]] = []
        academic_positions: list[str] = []
        candidate_homepages: list[str] = []
        if homepage and _is_candidate_homepage(homepage):
            candidate_homepages.append(homepage)
        wikidata_qid: str | None = None
        wikidata_url: str | None = None
        wikipedia_url: str | None = None
        wikipedia_summary: str | None = None
        identity_confidence = "none"
        needs_disambiguation = False

        def _append_extracted(items: list[dict[str, str]]) -> None:
            for extracted in items:
                if extracted.get("category") == "academy_fellow":
                    memberships.append(extracted)
                else:
                    honors.append(extracted)

        if not prestige_enabled:
            warnings.append("prestige external lookup is disabled by configuration")
        else:
            # 2. ORCID Public API (scholar-maintained homepage, biography, employments, distinctions)
            if orcid:
                orcid_info = await self._query_orcid(orcid, warnings, usage)
                if orcid_info is not None:
                    verification_sources.append("orcid")
                    orcid_url = f"https://orcid.org/{orcid}"
                    if orcid_url not in evidence_urls:
                        evidence_urls.append(orcid_url)
                    if not homepage and orcid_info.get("homepage"):
                        homepage = orcid_info["homepage"]
                    for url_item in orcid_info.get("homepages") or []:
                        if _is_candidate_homepage(url_item) and url_item not in candidate_homepages:
                            candidate_homepages.append(url_item)
                    for aff in orcid_info.get("affiliations") or []:
                        if aff not in affiliations:
                            affiliations.append(aff)
                    for pos in orcid_info.get("positions") or []:
                        if pos not in academic_positions:
                            academic_positions.append(pos)
                    for dist in orcid_info.get("distinctions") or []:
                        honors.append(
                            {
                                "label": dist,
                                "category": classify_honor_category(dist),
                                "source": "orcid",
                                "evidence_url": orcid_url,
                            }
                        )
                    bio_text = orcid_info.get("biography") or ""
                    if bio_text:
                        _append_extracted(
                            _extract_honors_from_text(bio_text, orcid_url, source="orcid")
                        )
                        for pos in _extract_positions_from_text(bio_text):
                            if pos not in academic_positions:
                                academic_positions.append(pos)
                    identity_confidence = "high"

            # 3. Wikidata structured honors, memberships, positions & Wikipedia sitelinks (en + zh)
            wd = await self._query_wikidata(
                name=name,
                orcid=orcid,
                affiliations=affiliations,
                warnings=warnings,
                usage=usage,
            )
            if wd is not None:
                verification_sources.append("wikidata")
                wikidata_qid = wd.get("qid")
                wikidata_url = wd.get("url")
                wd_conf = wd.get("confidence") or "low"
                if wd_conf == "high" or identity_confidence != "high":
                    if identity_confidence == "none" or (
                        wd_conf == "high"
                        or (wd_conf == "medium" and identity_confidence == "low")
                    ):
                        identity_confidence = wd_conf
                if wd_conf == "low":
                    needs_disambiguation = True
                if wikidata_url and wikidata_url not in evidence_urls:
                    evidence_urls.append(wikidata_url)
                if not homepage and wd.get("homepage"):
                    homepage = wd["homepage"]
                if wd.get("homepage") and _is_candidate_homepage(wd["homepage"]):
                    if wd["homepage"] not in candidate_homepages:
                        candidate_homepages.append(wd["homepage"])
                for aff in wd.get("employers") or []:
                    if aff not in affiliations:
                        affiliations.append(aff)
                # Only treat honors/memberships as verified when confidence is high/medium
                if wd_conf in {"high", "medium"}:
                    for award in wd.get("awards") or []:
                        honors.append(
                            {
                                "label": award,
                                "category": classify_honor_category(award),
                                "source": "wikidata",
                                "evidence_url": wikidata_url or "",
                            }
                        )
                    for member in wd.get("memberships") or []:
                        memberships.append(
                            {
                                "label": member,
                                "category": classify_honor_category(member),
                                "source": "wikidata",
                                "evidence_url": wikidata_url or "",
                            }
                        )
                    for pos in wd.get("positions") or []:
                        if pos not in academic_positions:
                            academic_positions.append(pos)
                    wd_desc = wd.get("description") or ""
                    if wd_desc and wikidata_url:
                        _append_extracted(
                            _extract_honors_from_text(wd_desc, wikidata_url, source="wikidata")
                        )

                    for lang, wiki_title in (
                        ("en", wd.get("enwiki_title")),
                        ("zh", wd.get("zhwiki_title")),
                    ):
                        if not wiki_title:
                            continue
                        wiki = await self._query_wikipedia(
                            wiki_title, warnings, usage, lang=lang
                        )
                        if wiki is not None:
                            verification_sources.append("wikipedia")
                            extract = wiki.get("extract") or ""
                            page_url = wiki.get("url") or ""
                            if not wikipedia_summary and extract:
                                wikipedia_summary = extract
                            if not wikipedia_url and page_url:
                                wikipedia_url = page_url
                            if page_url and page_url not in evidence_urls:
                                evidence_urls.append(page_url)
                            if extract and page_url:
                                _append_extracted(
                                    _extract_honors_from_text(extract, page_url, source="wikipedia")
                                )
                                for pos in _extract_positions_from_text(extract):
                                    if pos not in academic_positions:
                                        academic_positions.append(pos)

            # 4. Verified official homepage fallback (only when identity is high/medium
            #    and no top-tier honor has been verified yet).
            has_top_honor = any(
                item.get("category") in {"landmark_award", "academy_fellow", "society_fellow"}
                for item in [*honors, *memberships]
            )
            if identity_confidence in {"high", "medium"} and not has_top_honor and candidate_homepages:
                for hp_url in candidate_homepages[:2]:
                    hp_info = await self._query_homepage(
                        hp_url, name=name, affiliations=affiliations, usage=usage
                    )
                    if hp_info is None:
                        continue
                    hp_honors = hp_info.get("honors") or []
                    hp_positions = hp_info.get("positions") or []
                    if hp_honors or hp_positions:
                        verification_sources.append("homepage")
                        if hp_url not in evidence_urls:
                            evidence_urls.append(hp_url)
                        _append_extracted(hp_honors)
                        for pos in hp_positions:
                            if pos not in academic_positions:
                                academic_positions.append(pos)
                        if any(
                            h.get("category") in {"landmark_award", "academy_fellow", "society_fellow"}
                            for h in hp_honors
                        ):
                            break

        # Deduplicate honors and memberships by normalized label
        verified_honors = self._dedupe_records(honors)
        verified_memberships = self._dedupe_records(memberships)
        academic_positions = list(dict.fromkeys(p for p in academic_positions if p))[:5]

        prestige_tier = self._compute_tier(
            verified_honors, verified_memberships, openalex_metrics, affiliations
        )

        # Deduplicate verification_sources and evidence_urls preserving order
        dedup_sources = list(dict.fromkeys(verification_sources))
        dedup_urls = list(dict.fromkeys(url for url in evidence_urls if url))
        verification_summary_zh = self._build_summary_zh(
            name=name,
            affiliations=affiliations,
            academic_positions=academic_positions,
            verified_honors=verified_honors,
            verified_memberships=verified_memberships,
            openalex_metrics=openalex_metrics,
            identity_confidence=identity_confidence,
        )

        data: dict[str, Any] = {
            "name": name,
            "author_id": author_id,
            "orcid": orcid,
            "homepage": homepage,
            "affiliations": affiliations,
            "academic_positions": academic_positions,
            "openalex_metrics": openalex_metrics,
            "identity_match_confidence": identity_confidence,
            "needs_disambiguation": needs_disambiguation,
            "prestige_tier": prestige_tier,
            "verified_honors": verified_honors,
            "verified_memberships": verified_memberships,
            "verification_summary_zh": verification_summary_zh,
            "wikidata_qid": wikidata_qid,
            "wikidata_url": wikidata_url,
            "wikipedia_url": wikipedia_url,
            "wikipedia_summary": wikipedia_summary,
            "evidence_urls": dedup_urls,
            "verification_sources": dedup_sources,
            "coauthor_caveat": COAUTHOR_CAVEAT_ZH,
            "warnings": warnings,
        }
        return ToolResult(
            data=data,
            provider="+".join(dedup_sources) if dedup_sources else "prestige",
            cached=False,
            api_usage=[
                {
                    "provider": item.provider,
                    "count": max(0, int(item.count)),
                    "cost_usd": round(max(0.0, float(item.cost_usd)), 8),
                }
                for item in usage
            ],
        )

    @staticmethod
    def _dedupe_records(items: list[dict[str, str]]) -> list[dict[str, str]]:
        seen: set[str] = set()
        out: list[dict[str, str]] = []
        for item in items:
            label = clean_text(item.get("label"))
            if not label:
                continue
            key = label.lower()
            if key in seen:
                continue
            seen.add(key)
            out.append(dict(item))
        return out

    @staticmethod
    def _build_summary_zh(
        *,
        name: str,
        affiliations: list[str],
        academic_positions: list[str],
        verified_honors: list[dict[str, str]],
        verified_memberships: list[dict[str, str]],
        openalex_metrics: Mapping[str, Any],
        identity_confidence: str,
    ) -> str:
        bits: list[str] = []
        if affiliations:
            bits.append(affiliations[0])
        if academic_positions:
            bits.append(academic_positions[0])
        all_honors = [
            item["label"]
            for item in [*verified_honors, *verified_memberships]
            if item.get("label")
        ]
        if all_honors and identity_confidence in {"high", "medium"}:
            bits.append("已核实荣誉：" + "、".join(all_honors[:4]))
        h = openalex_metrics.get("h_index")
        c = openalex_metrics.get("cited_by_count")
        metric_bits = []
        if isinstance(h, int):
            metric_bits.append(f"h 指数 {h}")
        if isinstance(c, int):
            metric_bits.append(f"总被引 {c:,} 次")
        if metric_bits:
            bits.append("OpenAlex 学术指标：" + "，".join(metric_bits))
        return "；".join(bits) if bits else (name or "学者")

    @staticmethod
    def _compute_tier(
        honors: list[dict[str, str]],
        memberships: list[dict[str, str]],
        metrics: Mapping[str, Any],
        affiliations: list[str],
    ) -> str:
        categories = {item.get("category") for item in [*honors, *memberships]}
        if "landmark_award" in categories:
            return "landmark_award"
        if "academy_fellow" in categories:
            return "academy_fellow"
        if "society_fellow" in categories:
            return "society_fellow"
        h_index = metrics.get("h_index")
        cited = metrics.get("cited_by_count")
        if (
            (isinstance(h_index, int) and h_index >= 30)
            or (isinstance(cited, int) and cited >= 5000)
            or _has_top_institution(affiliations)
        ):
            return "top_institution_or_high_metrics"
        return "unverified"

    async def _http_json(
        self,
        url: str,
        *,
        params: Mapping[str, Any] | None = None,
        headers: Mapping[str, str] | None = None,
        timeout_s: float | None = None,
        provider_name: str,
        usage: list[ProviderUsage],
    ) -> Any:
        limiter = getattr(self.runtime, "prestige_interval", None)
        if limiter is not None:
            await limiter.acquire()
        merged_headers = {"User-Agent": "citeAgent/0.3 (academic-impact-survey)"}
        if headers:
            merged_headers.update(headers)
        payload, _ = await self.runtime.http.get_json(
            url, params=params, headers=merged_headers, timeout_s=timeout_s
        )
        usage.append(ProviderUsage(provider=provider_name, count=1, cost_usd=0.0))
        return payload

    async def _query_orcid(
        self,
        orcid: str,
        warnings: list[str],
        usage: list[ProviderUsage],
    ) -> dict[str, Any] | None:
        base = str(
            getattr(self.runtime.config, "orcid_api_base", "https://pub.orcid.org/v3.0")
            or "https://pub.orcid.org/v3.0"
        ).rstrip("/")
        try:
            payload = await self._http_json(
                f"{base}/{orcid}/record",
                headers={"Accept": "application/json"},
                provider_name="orcid",
                usage=usage,
            )
        except CiteAgentError as exc:
            warnings.append(f"ORCID lookup failed: {exc.message}")
            return None
        if not isinstance(payload, Mapping):
            return None

        homepage: str | None = None
        homepages: list[str] = []
        person = payload.get("person") if isinstance(payload.get("person"), Mapping) else {}
        bio_obj = person.get("biography") if isinstance(person.get("biography"), Mapping) else {}
        biography = clean_text(bio_obj.get("content")) or ""
        urls_block = (
            person.get("researcher-urls")
            if isinstance(person.get("researcher-urls"), Mapping)
            else {}
        )
        for item in urls_block.get("researcher-url") or []:
            if not isinstance(item, Mapping):
                continue
            url_obj = item.get("url")
            val = url_obj.get("value") if isinstance(url_obj, Mapping) else None
            cleaned = clean_text(val)
            if cleaned and cleaned.startswith(("http://", "https://")):
                if not homepage:
                    homepage = cleaned
                if cleaned not in homepages:
                    homepages.append(cleaned)

        affiliations: list[str] = []
        positions: list[str] = []
        distinctions: list[str] = []
        activities = (
            payload.get("activities-summary")
            if isinstance(payload.get("activities-summary"), Mapping)
            else {}
        )
        emp_block = (
            activities.get("employments")
            if isinstance(activities.get("employments"), Mapping)
            else {}
        )
        for group in emp_block.get("affiliation-group") or []:
            if not isinstance(group, Mapping):
                continue
            for summary_wrap in group.get("summaries") or []:
                if not isinstance(summary_wrap, Mapping):
                    continue
                summary = summary_wrap.get("employment-summary")
                if not isinstance(summary, Mapping):
                    continue
                role_title = clean_text(summary.get("role-title"))
                org = summary.get("organization")
                org_name = clean_text(org.get("name")) if isinstance(org, Mapping) else None
                if org_name and org_name not in affiliations:
                    affiliations.append(org_name)
                if role_title:
                    pos_label = f"{role_title} ({org_name})" if org_name else role_title
                    if pos_label not in positions:
                        positions.append(pos_label)

        dist_block = (
            activities.get("distinctions")
            if isinstance(activities.get("distinctions"), Mapping)
            else {}
        )
        for group in dist_block.get("affiliation-group") or []:
            if not isinstance(group, Mapping):
                continue
            for summary_wrap in group.get("summaries") or []:
                if not isinstance(summary_wrap, Mapping):
                    continue
                summary = summary_wrap.get("distinction-summary")
                if not isinstance(summary, Mapping):
                    continue
                role_title = clean_text(summary.get("role-title"))
                org = summary.get("organization")
                org_name = clean_text(org.get("name")) if isinstance(org, Mapping) else None
                label = (
                    f"{role_title} ({org_name})"
                    if role_title and org_name and org_name.lower() not in role_title.lower()
                    else (role_title or org_name)
                )
                if label and label not in distinctions:
                    distinctions.append(label)

        return {
            "homepage": homepage,
            "homepages": homepages,
            "biography": biography,
            "affiliations": affiliations,
            "positions": positions,
            "distinctions": distinctions,
        }

    async def _query_wikidata(
        self,
        *,
        name: str,
        orcid: str | None,
        affiliations: list[str],
        warnings: list[str],
        usage: list[ProviderUsage],
    ) -> dict[str, Any] | None:
        api_url = str(
            getattr(
                self.runtime.config,
                "wikidata_api_url",
                "https://www.wikidata.org/w/api.php",
            )
            or "https://www.wikidata.org/w/api.php"
        )
        candidate_qids: list[str] = []
        matched_by_orcid = False

        # Prefer exact ORCID lookup in Wikidata via P496
        if orcid:
            try:
                search_payload = await self._http_json(
                    api_url,
                    params={
                        "action": "query",
                        "list": "search",
                        "srsearch": f"haswbstatement:P496={orcid}",
                        "format": "json",
                        "srlimit": 3,
                    },
                    timeout_s=_WIKI_TIMEOUT_S,
                    provider_name="wikidata",
                    usage=usage,
                )
                hits = (
                    (search_payload.get("query") or {}).get("search")
                    if isinstance(search_payload, Mapping)
                    else []
                )
                for hit in hits or []:
                    if isinstance(hit, Mapping) and str(hit.get("title") or "").startswith("Q"):
                        candidate_qids.append(str(hit["title"]))
                        matched_by_orcid = True
            except CiteAgentError as exc:
                warnings.append(f"Wikidata ORCID search failed: {exc.message}")

        # Fallback to name search in Wikidata
        if not candidate_qids and name:
            try:
                search_payload = await self._http_json(
                    api_url,
                    params={
                        "action": "wbsearchentities",
                        "search": name,
                        "language": "en",
                        "type": "item",
                        "limit": 5,
                        "format": "json",
                    },
                    timeout_s=_WIKI_TIMEOUT_S,
                    provider_name="wikidata",
                    usage=usage,
                )
                for hit in (
                    search_payload.get("search")
                    if isinstance(search_payload, Mapping)
                    else []
                ) or []:
                    if isinstance(hit, Mapping) and str(hit.get("id") or "").startswith("Q"):
                        candidate_qids.append(str(hit["id"]))
            except CiteAgentError as exc:
                warnings.append(f"Wikidata search failed: {exc.message}")

        if not candidate_qids:
            return None

        try:
            entities_payload = await self._http_json(
                api_url,
                params={
                    "action": "wbgetentities",
                    "ids": "|".join(candidate_qids[:5]),
                    "props": "labels|descriptions|claims|sitelinks",
                    "languages": "en|zh",
                    "format": "json",
                },
                timeout_s=_WIKI_TIMEOUT_S,
                provider_name="wikidata",
                usage=usage,
            )
        except CiteAgentError as exc:
            warnings.append(f"Wikidata entity fetch failed: {exc.message}")
            return None

        entities = (
            entities_payload.get("entities")
            if isinstance(entities_payload, Mapping)
            else {}
        )
        if not isinstance(entities, Mapping):
            return None

        # Resolve candidate entities and pick the best academic match
        best_qid: str | None = None
        best_entity: Mapping[str, Any] | None = None
        best_confidence = "low"
        best_score = -1

        # Collect employer QIDs across candidates to verify affiliation overlap
        employer_qids_all: set[str] = set()
        for qid in candidate_qids[:5]:
            ent = entities.get(qid)
            if isinstance(ent, Mapping):
                claims = ent.get("claims") if isinstance(ent.get("claims"), Mapping) else {}
                employer_qids_all.update(_claim_qids(claims, "P108"))

        label_map = await self._resolve_qids(api_url, sorted(employer_qids_all), usage)

        norm_name = normalize_title(name)
        for qid in candidate_qids[:5]:
            ent = entities.get(qid)
            if not isinstance(ent, Mapping):
                continue
            claims = ent.get("claims") if isinstance(ent.get("claims"), Mapping) else {}
            # Must be human (P31 -> Q5) when P31 is present
            instance_of = _claim_qids(claims, "P31")
            if instance_of and "Q5" not in instance_of:
                continue
            ent_orcids = [strip_orcid(v) for v in _claim_strings(claims, "P496")]
            orcid_exact = bool(orcid and orcid in ent_orcids) or matched_by_orcid
            ent_label = _entity_label(ent) or ""
            desc = _entity_description(ent).lower()
            is_academic = any(kw in desc for kw in _ACADEMIC_KEYWORDS) or bool(
                _claim_qids(claims, "P166") or _claim_qids(claims, "P463") or ent_orcids
            )
            emp_labels = [
                label_map[eq] for eq in _claim_qids(claims, "P108") if eq in label_map
            ]
            aff_match = _affiliation_overlap(affiliations, emp_labels)
            name_exact = bool(norm_name and normalize_title(ent_label) == norm_name)

            score = 0
            conf = "low"
            if orcid_exact:
                score += 100
                conf = "high"
            elif name_exact and aff_match:
                score += 60
                conf = "medium"
            elif name_exact and is_academic and not affiliations:
                score += 20
                conf = "low"
            elif is_academic:
                score += 10
                conf = "low"
            else:
                continue

            if score > best_score:
                best_score = score
                best_qid = qid
                best_entity = ent
                best_confidence = conf

        if best_qid is None or best_entity is None:
            return None

        claims = (
            best_entity.get("claims")
            if isinstance(best_entity.get("claims"), Mapping)
            else {}
        )
        award_qids = _claim_qids(claims, "P166")
        member_qids = _claim_qids(claims, "P463")
        pos_qids = _claim_qids(claims, "P39")
        emp_qids = _claim_qids(claims, "P108")
        missing_qids = [
            q for q in [*award_qids, *member_qids, *pos_qids, *emp_qids] if q not in label_map
        ]
        if missing_qids:
            label_map.update(await self._resolve_qids(api_url, missing_qids, usage))

        awards = [label_map[q] for q in award_qids if q in label_map]
        memberships = [label_map[q] for q in member_qids if q in label_map]
        positions = [label_map[q] for q in pos_qids if q in label_map]
        employers = [label_map[q] for q in emp_qids if q in label_map]
        websites = _claim_strings(claims, "P856")
        homepage = websites[0] if websites else None

        sitelinks = (
            best_entity.get("sitelinks")
            if isinstance(best_entity.get("sitelinks"), Mapping)
            else {}
        )
        enwiki_entry = sitelinks.get("enwiki")
        enwiki_title = (
            str(enwiki_entry.get("title")).strip()
            if isinstance(enwiki_entry, Mapping) and enwiki_entry.get("title")
            else None
        )
        zhwiki_entry = sitelinks.get("zhwiki")
        zhwiki_title = (
            str(zhwiki_entry.get("title")).strip()
            if isinstance(zhwiki_entry, Mapping) and zhwiki_entry.get("title")
            else None
        )

        return {
            "qid": best_qid,
            "url": f"https://www.wikidata.org/wiki/{best_qid}",
            "confidence": best_confidence,
            "description": _entity_description(best_entity),
            "awards": awards,
            "memberships": memberships,
            "positions": positions,
            "employers": employers,
            "homepage": homepage,
            "enwiki_title": enwiki_title,
            "zhwiki_title": zhwiki_title,
        }

    async def _resolve_qids(
        self,
        api_url: str,
        qids: list[str],
        usage: list[ProviderUsage],
    ) -> dict[str, str]:
        resolved: dict[str, str] = {}
        unique = list(dict.fromkeys(q for q in qids if q.startswith("Q")))
        for start in range(0, len(unique), 50):
            batch = unique[start : start + 50]
            try:
                payload = await self._http_json(
                    api_url,
                    params={
                        "action": "wbgetentities",
                        "ids": "|".join(batch),
                        "props": "labels",
                        "languages": "en|zh",
                        "format": "json",
                    },
                    timeout_s=_WIKI_TIMEOUT_S,
                    provider_name="wikidata",
                    usage=usage,
                )
            except CiteAgentError:
                continue
            entities = (
                payload.get("entities") if isinstance(payload, Mapping) else {}
            )
            if not isinstance(entities, Mapping):
                continue
            for qid, entity in entities.items():
                if isinstance(entity, Mapping):
                    label = _entity_label(entity)
                    if label:
                        resolved[str(qid)] = label
        return resolved

    async def _query_wikipedia(
        self,
        title: str,
        warnings: list[str],
        usage: list[ProviderUsage],
        *,
        lang: str = "en",
    ) -> dict[str, str] | None:
        if lang == "zh":
            base = "https://zh.wikipedia.org/api/rest_v1/page/summary"
            default_page_prefix = "https://zh.wikipedia.org/wiki"
        else:
            base = str(
                getattr(
                    self.runtime.config,
                    "wikipedia_api_base",
                    "https://en.wikipedia.org/api/rest_v1/page/summary",
                )
                or "https://en.wikipedia.org/api/rest_v1/page/summary"
            ).rstrip("/")
            default_page_prefix = "https://en.wikipedia.org/wiki"
        encoded_title = quote(title.replace(" ", "_"), safe="")
        try:
            payload = await self._http_json(
                f"{base}/{encoded_title}",
                timeout_s=_WIKI_TIMEOUT_S,
                provider_name="wikipedia",
                usage=usage,
            )
        except CiteAgentError as exc:
            warnings.append(f"Wikipedia ({lang}) summary lookup failed: {exc.message}")
            return None
        if not isinstance(payload, Mapping):
            return None
        extract = clean_text(payload.get("extract"))
        content_urls = payload.get("content_urls")
        desktop = content_urls.get("desktop") if isinstance(content_urls, Mapping) else None
        page_url = (
            clean_text(desktop.get("page"))
            if isinstance(desktop, Mapping)
            else None
        ) or f"{default_page_prefix}/{encoded_title}"
        if not extract:
            return None
        return {"extract": extract[:1800], "url": page_url}

    async def _query_homepage(
        self,
        url: str,
        *,
        name: str,
        affiliations: list[str],
        usage: list[ProviderUsage],
    ) -> dict[str, Any] | None:
        """Best-effort, SSRF-safe extraction of explicit honors/positions from a verified homepage."""
        if not _is_candidate_homepage(url):
            return None
        try:
            raw_bytes, resp = await self.runtime.http.get_bytes(
                url,
                headers={
                    "User-Agent": "citeAgent/0.5 (academic-impact-survey)",
                    "Accept": "text/html,application/xhtml+xml,text/plain;q=0.9",
                },
                timeout_s=8.0,
                max_bytes=512_000,
            )
        except CiteAgentError:
            return None
        except Exception:  # noqa: BLE001
            return None
        ctype = str((resp.headers or {}).get("content-type") or "").lower()
        if ctype and not any(tok in ctype for tok in ("text/html", "text/plain", "xhtml")):
            return None
        text = _html_to_plain_text(raw_bytes)
        if not text or not _page_matches_scholar(text, name, affiliations):
            return None
        usage.append(ProviderUsage(provider="homepage", count=1, cost_usd=0.0))
        honors = _extract_honors_from_text(text, url, source="homepage")
        positions = _extract_positions_from_text(text)
        if not honors and not positions:
            return None
        return {"honors": honors, "positions": positions}


__all__ = [
    "COAUTHOR_CAVEAT_ZH",
    "ScholarPrestigeVerifier",
    "classify_honor_category",
]
