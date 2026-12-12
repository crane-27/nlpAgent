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

import re
from typing import Any, Mapping
from urllib.parse import quote

from ...core.errors import CiteAgentError
from ..contracts import ProviderUsage
from ..envelope import ToolResult
from ..ids import canonical_author_id, normalize_title
from ..providers.base import clean_text, strip_orcid
from ..schemas import VerifyScholarPrestigeInput

COAUTHOR_CAVEAT_ZH = (
    "注意：某位知名学者出现在后续论文的共同作者或通讯作者名单中，只能说明其参与或指导了该论文，"
    "不能自动等同于该学者的个人显性评价。"
)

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
    r"\bieee fellow\b",
    r"\bfellow of the ieee\b",
    r"\bacm fellow\b",
    r"\bfellow of the association for computing machinery\b",
    r"\bacl fellow\b",
    r"\bfellow of the association for computational linguistics\b",
    r"\baaai fellow\b",
    r"\bisca fellow\b",
    r"\biapr fellow\b",
    r"\bsiam fellow\b",
    r"\baps fellow\b",
    r"\baaas fellow\b",
    r"\bccf fellow\b",
    r"\bfellow of\b",
    r"会士",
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
    "google",
    "deepmind",
    "openai",
    "meta ai",
    "microsoft research",
    "allen institute",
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


def _extract_honors_from_summary(summary: str, source_url: str) -> list[dict[str, str]]:
    """Extract only explicit, unambiguous title phrases from a Wikipedia summary."""
    found: list[dict[str, str]] = []
    seen: set[str] = set()
    patterns = [
        (r"(Nobel Prize(?:\s+in\s+[A-Za-z\s]+)?)", "landmark_award"),
        (r"(Turing Award)", "landmark_award"),
        (r"(Fields Medal)", "landmark_award"),
        (r"(IEEE Fellow|Fellow of the IEEE)", "society_fellow"),
        (r"(ACM Fellow|Fellow of the ACM)", "society_fellow"),
        (r"(ACL Fellow|Fellow of the ACL)", "society_fellow"),
        (r"(AAAI Fellow|Fellow of the AAAI)", "society_fellow"),
        (r"(ISCA Fellow)", "society_fellow"),
        (
            r"(Member of the National Academy of (?:Sciences|Engineering|Medicine))",
            "academy_fellow",
        ),
        (r"(Fellow of the Royal Society)", "academy_fellow"),
        (r"(Chinese Academy of (?:Sciences|Engineering))", "academy_fellow"),
    ]
    for regex, category in patterns:
        for match in re.finditer(regex, summary, flags=re.IGNORECASE):
            label = clean_text(match.group(1))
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
                    "source": "wikipedia",
                    "evidence_url": source_url,
                }
            )
    return found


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
            except CiteAgentError as exc:
                warnings.append(f"OpenAlex author lookup failed: {exc.message}")

        honors: list[dict[str, str]] = []
        memberships: list[dict[str, str]] = []
        wikidata_qid: str | None = None
        wikidata_url: str | None = None
        wikipedia_url: str | None = None
        wikipedia_summary: str | None = None
        identity_confidence = "none"
        needs_disambiguation = False

        if not prestige_enabled:
            warnings.append("prestige external lookup is disabled by configuration")
        else:
            # 2. ORCID Public API (scholar-maintained homepage, employments, distinctions)
            if orcid:
                orcid_info = await self._query_orcid(orcid, warnings, usage)
                if orcid_info is not None:
                    verification_sources.append("orcid")
                    orcid_url = f"https://orcid.org/{orcid}"
                    if orcid_url not in evidence_urls:
                        evidence_urls.append(orcid_url)
                    if not homepage and orcid_info.get("homepage"):
                        homepage = orcid_info["homepage"]
                    for aff in orcid_info.get("affiliations") or []:
                        if aff not in affiliations:
                            affiliations.append(aff)
                    for dist in orcid_info.get("distinctions") or []:
                        honors.append(
                            {
                                "label": dist,
                                "category": classify_honor_category(dist),
                                "source": "orcid",
                                "evidence_url": orcid_url,
                            }
                        )
                    identity_confidence = "high"

            # 3. Wikidata structured honors & memberships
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
                    wiki_title = wd.get("enwiki_title")
                    if wiki_title:
                        wiki = await self._query_wikipedia(wiki_title, warnings, usage)
                        if wiki is not None:
                            verification_sources.append("wikipedia")
                            wikipedia_summary = wiki.get("extract")
                            wikipedia_url = wiki.get("url")
                            if wikipedia_url and wikipedia_url not in evidence_urls:
                                evidence_urls.append(wikipedia_url)
                            if wikipedia_summary and wikipedia_url:
                                for extracted in _extract_honors_from_summary(
                                    wikipedia_summary, wikipedia_url
                                ):
                                    if extracted["category"] == "academy_fellow":
                                        memberships.append(extracted)
                                    else:
                                        honors.append(extracted)

        # Deduplicate honors and memberships by normalized label
        verified_honors = self._dedupe_records(honors)
        verified_memberships = self._dedupe_records(memberships)

        prestige_tier = self._compute_tier(
            verified_honors, verified_memberships, openalex_metrics, affiliations
        )

        # Deduplicate verification_sources and evidence_urls preserving order
        dedup_sources = list(dict.fromkeys(verification_sources))
        dedup_urls = list(dict.fromkeys(url for url in evidence_urls if url))

        data: dict[str, Any] = {
            "name": name,
            "author_id": author_id,
            "orcid": orcid,
            "homepage": homepage,
            "affiliations": affiliations,
            "openalex_metrics": openalex_metrics,
            "identity_match_confidence": identity_confidence,
            "needs_disambiguation": needs_disambiguation,
            "prestige_tier": prestige_tier,
            "verified_honors": verified_honors,
            "verified_memberships": verified_memberships,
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
            url, params=params, headers=merged_headers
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
        person = payload.get("person") if isinstance(payload.get("person"), Mapping) else {}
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
                homepage = cleaned
                break

        affiliations: list[str] = []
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
                org = summary.get("organization")
                org_name = clean_text(org.get("name")) if isinstance(org, Mapping) else None
                if org_name and org_name not in affiliations:
                    affiliations.append(org_name)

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
            "affiliations": affiliations,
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
        emp_qids = _claim_qids(claims, "P108")
        missing_qids = [
            q for q in [*award_qids, *member_qids, *emp_qids] if q not in label_map
        ]
        if missing_qids:
            label_map.update(await self._resolve_qids(api_url, missing_qids, usage))

        awards = [label_map[q] for q in award_qids if q in label_map]
        memberships = [label_map[q] for q in member_qids if q in label_map]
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

        return {
            "qid": best_qid,
            "url": f"https://www.wikidata.org/wiki/{best_qid}",
            "confidence": best_confidence,
            "awards": awards,
            "memberships": memberships,
            "employers": employers,
            "homepage": homepage,
            "enwiki_title": enwiki_title,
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
    ) -> dict[str, str] | None:
        base = str(
            getattr(
                self.runtime.config,
                "wikipedia_api_base",
                "https://en.wikipedia.org/api/rest_v1/page/summary",
            )
            or "https://en.wikipedia.org/api/rest_v1/page/summary"
        ).rstrip("/")
        encoded_title = quote(title.replace(" ", "_"), safe="")
        try:
            payload = await self._http_json(
                f"{base}/{encoded_title}",
                provider_name="wikipedia",
                usage=usage,
            )
        except CiteAgentError as exc:
            warnings.append(f"Wikipedia summary lookup failed: {exc.message}")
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
        ) or f"https://en.wikipedia.org/wiki/{encoded_title}"
        if not extract:
            return None
        return {"extract": extract[:1200], "url": page_url}


__all__ = [
    "COAUTHOR_CAVEAT_ZH",
    "ScholarPrestigeVerifier",
    "classify_honor_category",
]
