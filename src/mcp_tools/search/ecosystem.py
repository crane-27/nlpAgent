"""Open-source, model/dataset hub, and technical community impact analyzer.

Covers Bonus Dimension 1 (other-dimensional impact beyond paper citations):
1. GitHub REST API (``https://api.github.com``): primary repository, stars,
   forks, downstream reuse / wrapper repositories, and industrial deployment
   signals (ONNX, TensorRT, ComfyUI, Docker, API/SDK, WebUI, etc.);
2. HuggingFace Hub API (``https://huggingface.co/api``): public models,
   datasets, Spaces (live demos), downloads, likes, and derivative ecosystem;
3. Hacker News Algolia API (``https://hn.algolia.com/api/v1/search``):
   technical community discussions, points, and comment counts.

All three APIs work without keys; optional ``GITHUB_TOKEN`` and ``HF_TOKEN``
raise rate limits when configured.  Partial upstream failures degrade cleanly
with structured ``warnings`` rather than aborting the analysis.
"""

from __future__ import annotations

import base64
import re
from typing import Any, Mapping
from urllib.parse import quote

from ...core.errors import CiteAgentError
from ...utils import utc_now
from ..contracts import ProviderUsage
from ..envelope import ToolResult
from ..ids import normalize_title
from ..providers.base import clean_text
from ..schemas import AnalyzeOpenSourceImpactInput

ECOSYSTEM_CAVEAT_ZH = (
    "注意：开源项目、模型下载与社区讨论统计基于公开接口按方法简称/论文标题检索的即时快照，"
    "反映开源生态与社区活跃度，不能替代论文正文引用核查；仓库匹配和演示仅为线索，依赖声明不能证明生产部署或实际使用。"
)

_GITHUB_REPO_URL_RE = re.compile(
    r"https?://(?:www\.)?github\.com/([A-Za-z0-9_.-]+)/([A-Za-z0-9_.-]+?)(?:\.git)?(?:/|$)",
    re.IGNORECASE,
)

_INDUSTRIAL_KEYWORDS: dict[str, tuple[str, ...]] = {
    "inference_runtime": ("onnx", "tensorrt", "openvino", "mlx", "gguf", "vllm", "triton", "cpp", "rust"),
    "deployment_packaging": ("docker", "kubernetes", "fastapi", "server", "api", "sdk", "microservice", "cloud"),
    "workflow_plugin": ("comfyui", "webui", "gradio", "streamlit", "plugin", "extension", "node", "app"),
    "edge_or_realtime": ("realtime", "real-time", "streaming", "mobile", "android", "ios", "edge", "low-latency"),
    "fine_tune_or_derivative": ("finetune", "fine-tune", "lora", "multilingual", "checkpoint", "train", "wrapper"),
}

_STOPWORDS = {
    "a", "an", "the", "of", "for", "with", "in", "on", "to", "via", "and", "or",
    "by", "from", "using", "based", "towards", "toward", "study", "analysis",
    "survey", "approach", "method", "model", "framework", "system", "neural",
    "deep", "learning", "large", "language", "speech", "text",
}


def extract_method_name(paper_title: str, keywords: list[str] | None = None) -> str | None:
    """Extract a distinctive short method acronym from a paper title or keywords."""
    for kw in keywords or []:
        cleaned = clean_text(kw)
        if cleaned and 2 <= len(cleaned) <= 40:
            return cleaned
    title = clean_text(paper_title) or ""
    if not title:
        return None
    for sep in (":", "：", " - ", " — ", " – "):
        if sep in title:
            prefix = title.split(sep, 1)[0].strip()
            words = prefix.split()
            if 2 <= len(prefix) <= 32 and 1 <= len(words) <= 4:
                return prefix
    return None


def _distinctive_tokens(text: str) -> list[str]:
    norm = normalize_title(text)
    return [tok for tok in norm.split() if len(tok) >= 3 and tok not in _STOPWORDS]


def _matches_project(
    haystack: str,
    *,
    method_name: str | None,
    paper_title: str,
    extra_keywords: list[str],
) -> bool:
    raw = (haystack or "").lower()
    if not raw.strip():
        return False
    norm_haystack = normalize_title(raw)
    compact_haystack = re.sub(r"[^a-z0-9]+", "", raw)

    # 1. Exact acronym / method name match (with punctuation-insensitive fallback e.g. f5-tts == f5tts)
    for term in [*(extra_keywords or []), *( [method_name] if method_name else [] )]:
        cleaned = (clean_text(term) or "").lower()
        if not cleaned:
            continue
        compact_term = re.sub(r"[^a-z0-9]+", "", cleaned)
        if len(cleaned) >= 4 and (cleaned in raw or (len(compact_term) >= 4 and compact_term in compact_haystack)):
            return True
        if len(cleaned) >= 2 and re.search(rf"(?<![a-z0-9]){re.escape(cleaned)}(?![a-z0-9])", raw):
            return True

    # 2. Significant overlap with distinctive title tokens
    tokens = _distinctive_tokens(paper_title)
    if len(tokens) >= 2:
        hits = sum(1 for tok in tokens if tok in norm_haystack)
        if hits >= min(3, len(tokens)):
            return True
    return False


def _detect_industrial_signals(repos: list[dict[str, Any]], spaces: list[dict[str, Any]]) -> list[dict[str, Any]]:
    buckets: dict[str, list[str]] = {}
    for repo in repos:
        text = " ".join(
            [
                str(repo.get("full_name") or ""),
                str(repo.get("description") or ""),
                " ".join(str(t) for t in (repo.get("topics") or [])),
            ]
        ).lower()
        url = str(repo.get("html_url") or "")
        for category, kws in _INDUSTRIAL_KEYWORDS.items():
            if any(kw in text for kw in kws):
                buckets.setdefault(category, [])
                if url and url not in buckets[category]:
                    buckets[category].append(url)
    if spaces:
        buckets.setdefault("live_community_demo", [])
        for space in spaces[:5]:
            url = str(space.get("url") or "")
            if url and url not in buckets["live_community_demo"]:
                buckets["live_community_demo"].append(url)
    return [
        {"category": cat, "count": len(urls), "evidence_urls": urls[:5]}
        for cat, urls in sorted(buckets.items())
    ]


def _build_summary_zh(
    *,
    label: str,
    gh: Mapping[str, Any],
    hf: Mapping[str, Any],
    hn: list[dict[str, Any]],
    industrial: list[dict[str, Any]],
) -> str:
    parts: list[str] = []
    primary = gh.get("primary_repo")
    if isinstance(primary, Mapping) and primary.get("full_name"):
        parts.append(
            f"GitHub 主仓库候选 {primary['full_name']} 获 {primary.get('stars', 0)} Stars / "
            f"{primary.get('forks', 0)} Forks，共检索到 {gh.get('matched_repo_count', 0)} 个相关仓库"
            f"（含 {len(gh.get('related_repos') or [])} 个其他相关项目）"
        )
    elif gh.get("matched_repo_count"):
        parts.append(
            f"GitHub 共检索到 {gh['matched_repo_count']} 个相关项目，累计 {gh.get('total_stars', 0)} Stars"
        )

    models_cnt = hf.get("models_count", 0)
    datasets_cnt = hf.get("datasets_count", 0)
    spaces_cnt = hf.get("spaces_count", 0)
    if models_cnt or datasets_cnt or spaces_cnt:
        models_cnt, datasets_cnt, spaces_cnt = [
            v if v is not None else "未知" for v in (models_cnt, datasets_cnt, spaces_cnt)]
        downloads = hf.get("total_model_downloads")
        parts.append(
            f"HuggingFace 检索到 {models_cnt} 个模型（近期累计下载 {downloads if downloads is not None else '未知'}）、"
            f"{datasets_cnt} 个数据集与 {spaces_cnt} 个在线演示 Space"
        )
    if hn:
        top_points = max(int(item.get("points") or 0) for item in hn)
        parts.append(f"Hacker News 检索到 {len(hn)} 条技术社区讨论（最高 {top_points} 赞）")
    if industrial:
        cats = "、".join(item["category"] for item in industrial)
        parts.append(f"发现工程关键词或演示线索（{cats}）")
    if not parts:
        return f"围绕「{label}」未在公开开源与社区接口中检索到显著匹配记录（受接口限流或命名差异限制）。"
    return f"「{label}」开源与社区生态观测：" + "；".join(parts) + "。"


class EcosystemImpactAnalyzer:
    """Query GitHub, HuggingFace Hub, and Hacker News for non-citation impact."""

    def __init__(self, runtime: Any) -> None:
        self.runtime = runtime

    async def analyze(self, payload: AnalyzeOpenSourceImpactInput) -> ToolResult:
        config = getattr(self.runtime, "config", None)
        enabled = bool(getattr(config, "ecosystem_enabled", True))
        paper_title = clean_text(payload.paper_title) or ""
        extra_keywords = [
            kw for kw in (clean_text(k) for k in payload.keywords) if kw
        ]
        method_name = extract_method_name(paper_title, extra_keywords)
        primary_query = method_name or paper_title
        limit = payload.max_results

        warnings: list[str] = []
        usage: list[ProviderUsage] = []
        verification_sources: list[str] = []
        evidence_urls: list[str] = []

        github_data: dict[str, Any] = {
            "primary_repo": None,
            "downstream_repos": [],
            "matched_repo_count": 0,
            "downstream_repo_count": 0,
            "total_stars": 0,
            "total_forks": 0,
        }
        hf_data: dict[str, Any] = {
            "models": [],
            "datasets": [],
            "spaces": [],
            "models_count": 0,
            "datasets_count": 0,
            "spaces_count": 0,
            "total_model_downloads": 0,
            "total_dataset_downloads": 0,
            "total_space_likes": 0,
        }
        hn_items: list[dict[str, Any]] = []

        if not enabled:
            warnings.append("ecosystem external lookup is disabled by configuration")
        else:
            gh = await self._query_github(
                query=primary_query,
                method_name=method_name,
                paper_title=paper_title,
                extra_keywords=extra_keywords,
                repo_url=payload.repo_url,
                limit=limit,
                warnings=warnings,
                usage=usage,
            )
            if gh is not None:
                github_data = gh
                verification_sources.append("github")
                if isinstance(gh.get("primary_repo"), dict) and gh["primary_repo"].get("html_url"):
                    evidence_urls.append(str(gh["primary_repo"]["html_url"]))
                for repo in gh.get("related_repos") or []:
                    if isinstance(repo, dict) and repo.get("html_url"):
                        evidence_urls.append(str(repo["html_url"]))

            hf = await self._query_huggingface(
                query=primary_query,
                method_name=method_name,
                paper_title=paper_title,
                extra_keywords=extra_keywords,
                limit=limit,
                warnings=warnings,
                usage=usage,
            )
            if hf is not None:
                hf_data = hf
                verification_sources.append("huggingface")
                for bucket in ("models", "datasets", "spaces"):
                    for item in hf.get(bucket) or []:
                        if isinstance(item, dict) and item.get("url"):
                            evidence_urls.append(str(item["url"]))

            hn = await self._query_hackernews(
                query=primary_query,
                method_name=method_name,
                paper_title=paper_title,
                extra_keywords=extra_keywords,
                limit=min(limit, 10),
                warnings=warnings,
                usage=usage,
            )
            if hn is not None:
                hn_items = hn
                verification_sources.append("hackernews")
                for item in hn:
                    if item.get("hn_url"):
                        evidence_urls.append(str(item["hn_url"]))

        for bucket, count, metric in (("models", "models_count", "total_model_downloads"),
                                      ("datasets", "datasets_count", "total_dataset_downloads"),
                                      ("spaces", "spaces_count", "total_space_likes")):
            if "huggingface" not in verification_sources or any(
                    w.startswith(f"HuggingFace {bucket} lookup failed") for w in warnings):
                hf_data[count] = hf_data[metric] = None
        if "github" not in verification_sources:
            github_data["total_stars"] = github_data["total_forks"] = None
        all_repos: list[dict[str, Any]] = []
        if isinstance(github_data.get("primary_repo"), dict):
            all_repos.append(github_data["primary_repo"])
        all_repos.extend(github_data.get("related_repos") or [])
        industrial = _detect_industrial_signals(all_repos, hf_data.get("spaces") or [])

        label = method_name or paper_title
        summary_zh = _build_summary_zh(
            label=label,
            gh=github_data,
            hf=hf_data,
            hn=hn_items,
            industrial=industrial,
        )
        for dependency in github_data.get("downstream_repos") or []:
            evidence_urls.append(dependency["dependency_url"])
        if github_data.get("downstream_repo_count"):
            summary_zh += f"其中 {github_data['downstream_repo_count']} 个仓库有可回查的直接依赖声明。"
        if hf_data["total_model_downloads"] is None:
            summary_zh += "模型下载量未知。"
        dedup_urls = list(dict.fromkeys(u for u in evidence_urls if u))
        dedup_sources = list(dict.fromkeys(verification_sources))

        data: dict[str, Any] = {
            "paper_id": payload.paper_id,
            "paper_title": paper_title,
            "method_name": method_name,
            "query": primary_query,
            "scholar_name": clean_text(payload.scholar_name),
            "github": github_data,
            "huggingface": hf_data,
            "community_discussions": hn_items,
            "industrial_adoption_signals": industrial,
            "summary_zh": summary_zh,
            "evidence_urls": dedup_urls,
            "verification_sources": dedup_sources,
            "retrieved_at": utc_now(),
            "caveat": ECOSYSTEM_CAVEAT_ZH,
            "warnings": warnings,
        }
        return ToolResult(
            data=data,
            provider="+".join(dedup_sources) if dedup_sources else "ecosystem",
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

    async def _http_json(
        self,
        url: str,
        *,
        params: Mapping[str, Any] | None = None,
        headers: Mapping[str, str] | None = None,
        provider_name: str,
        usage: list[ProviderUsage],
    ) -> Any:
        limiter = getattr(self.runtime, "ecosystem_interval", None)
        if limiter is not None:
            await limiter.acquire()
        merged_headers = {
            "User-Agent": "citeAgent/0.3 (academic-impact-survey)",
            "Accept": "application/json",
        }
        if headers:
            merged_headers.update(headers)
        payload, _ = await self.runtime.http.get_json(
            url, params=params, headers=merged_headers
        )
        usage.append(ProviderUsage(provider=provider_name, count=1, cost_usd=0.0))
        return payload

    @staticmethod
    def _normalize_github_repo(raw: Mapping[str, Any]) -> dict[str, Any]:
        license_obj = raw.get("license")
        license_name = (
            clean_text(license_obj.get("spdx_id") or license_obj.get("name"))
            if isinstance(license_obj, Mapping)
            else None
        )
        return {
            "full_name": clean_text(raw.get("full_name")) or "",
            "html_url": clean_text(raw.get("html_url")) or "",
            "description": clean_text(raw.get("description")) or "",
            "stars": int(raw.get("stargazers_count") or 0),
            "forks": int(raw.get("forks_count") or 0),
            "open_issues": int(raw.get("open_issues_count") or 0),
            "language": clean_text(raw.get("language")),
            "license": license_name,
            "topics": [str(t) for t in (raw.get("topics") or []) if t],
            "created_at": clean_text(raw.get("created_at")),
            "updated_at": clean_text(raw.get("pushed_at") or raw.get("updated_at")),
            "is_fork": bool(raw.get("fork")),
        }

    async def _query_github(
        self,
        *,
        query: str,
        method_name: str | None,
        paper_title: str,
        extra_keywords: list[str],
        repo_url: str | None,
        limit: int,
        warnings: list[str],
        usage: list[ProviderUsage],
    ) -> dict[str, Any] | None:
        config = getattr(self.runtime, "config", None)
        base = str(
            getattr(config, "github_api_base", "https://api.github.com")
            or "https://api.github.com"
        ).rstrip("/")
        token = clean_text(getattr(config, "github_token", None))
        headers: dict[str, str] = {"Accept": "application/vnd.github+json"}
        if token:
            headers["Authorization"] = f"Bearer {token}"

        explicit_primary: dict[str, Any] | None = None
        if repo_url:
            match = _GITHUB_REPO_URL_RE.match(repo_url.strip())
            if match:
                owner, repo = match.group(1), match.group(2)
                try:
                    raw_repo = await self._http_json(
                        f"{base}/repos/{owner}/{repo}",
                        headers=headers,
                        provider_name="github",
                        usage=usage,
                    )
                    if isinstance(raw_repo, Mapping) and raw_repo.get("full_name"):
                        explicit_primary = self._normalize_github_repo(raw_repo)
                except CiteAgentError as exc:
                    warnings.append(f"GitHub direct repo lookup failed: {exc.message}")

        matched: list[dict[str, Any]] = []
        seen_names: set[str] = set()
        if explicit_primary:
            matched.append(explicit_primary)
            seen_names.add(explicit_primary["full_name"].lower())

        try:
            search_q = f'"{query}" in:name,description,readme' if len(query) <= 40 else query
            payload = await self._http_json(
                f"{base}/search/repositories",
                params={
                    "q": search_q,
                    "sort": "stars",
                    "order": "desc",
                    "per_page": min(max(limit * 2, 10), 30),
                },
                headers=headers,
                provider_name="github",
                usage=usage,
            )
            items = payload.get("items") if isinstance(payload, Mapping) else []
            for raw in items or []:
                if not isinstance(raw, Mapping):
                    continue
                norm = self._normalize_github_repo(raw)
                key = norm["full_name"].lower()
                if not key or key in seen_names:
                    continue
                haystack = " ".join(
                    [norm["full_name"], norm["description"], " ".join(norm["topics"])]
                )
                if not _matches_project(
                    haystack,
                    method_name=method_name,
                    paper_title=paper_title,
                    extra_keywords=extra_keywords,
                ):
                    continue
                seen_names.add(key)
                matched.append(norm)
        except CiteAgentError as exc:
            warnings.append(f"GitHub search failed: {exc.message}")
            if explicit_primary is None:
                return None

        if not matched:
            return {
                "primary_repo": None,
                "downstream_repos": [],
                "matched_repo_count": 0,
                "downstream_repo_count": 0,
                "total_stars": 0,
                "total_forks": 0,
            }

        if explicit_primary is not None:
            primary = explicit_primary
            downstream = [
                r for r in matched if r["full_name"].lower() != primary["full_name"].lower()
            ]
        else:
            sorted_repos = sorted(matched, key=lambda r: (-r["stars"], -r["forks"], r["full_name"]))
            primary = sorted_repos[0]
            downstream = sorted_repos[1:]

        downstream = sorted(downstream, key=lambda r: (-r["stars"], -r["forks"], r["full_name"]))[:limit]
        # A title hit is only a lead. Verify explicit upstream references in
        # dependency manifests, never fetch or execute the referenced code.
        checked = []
        primary["selection_basis"] = "supplied_url" if explicit_primary else "search_stars"
        upstream = re.escape(primary["full_name"])
        link = re.compile(r"(?:github\.com[/:])" + upstream + r"(?:\.git)?(?=[@#/\s'\"?]|$)", re.I)
        for repo in downstream[:3]:
            slug = repo["full_name"]
            if not re.fullmatch(r"[\w.-]+/[\w.-]+", slug):
                continue
            for filename in ("requirements.txt", "pyproject.toml"):
                try:
                    obj = await self._http_json(f"{base}/repos/{slug}/contents/{filename}",
                                                headers=headers, provider_name="github", usage=usage)
                    if not isinstance(obj, Mapping) or obj.get("encoding") != "base64":
                        continue
                    content = base64.b64decode(obj.get("content") or "").decode("utf8", "replace")
                except (CiteAgentError, ValueError, TypeError):
                    continue
                for line in content.splitlines():
                    stripped = line.strip()
                    if not stripped or stripped.startswith("#") or not link.search(stripped.split(" #")[0]):
                        continue
                    if filename == "pyproject.toml" and not re.search(r"git\s*=|@\s*git\+", stripped):
                        continue
                    repo["dependency_url"] = obj.get("html_url") or repo["html_url"] + "/blob/HEAD/" + filename
                    repo["dependency_quote"] = stripped[:350]
                    checked.append(repo)
                    break
                if repo.get("dependency_url"):
                    break
        all_counted = [primary, *downstream]
        return {
            "primary_repo": primary,
            "related_repos": downstream,
            "downstream_repos": checked,
            "matched_repo_count": len(matched),
            "downstream_repo_count": len(checked),
            "total_stars": sum(int(r.get("stars") or 0) for r in all_counted),
            "total_forks": sum(int(r.get("forks") or 0) for r in all_counted),
        }

    async def _query_huggingface(
        self,
        *,
        query: str,
        method_name: str | None,
        paper_title: str,
        extra_keywords: list[str],
        limit: int,
        warnings: list[str],
        usage: list[ProviderUsage],
    ) -> dict[str, Any] | None:
        config = getattr(self.runtime, "config", None)
        base = str(
            getattr(config, "hf_api_base", "https://huggingface.co/api")
            or "https://huggingface.co/api"
        ).rstrip("/")
        token = clean_text(getattr(config, "hf_token", None))
        headers: dict[str, str] = {}
        if token:
            headers["Authorization"] = f"Bearer {token}"

        any_ok = False
        models: list[dict[str, Any]] = []
        datasets: list[dict[str, Any]] = []
        spaces: list[dict[str, Any]] = []

        # Models
        try:
            raw_models = await self._http_json(
                f"{base}/models",
                params={
                    "search": query,
                    "sort": "downloads",
                    "direction": -1,
                    "limit": min(max(limit * 2, 10), 25),
                },
                headers=headers,
                provider_name="huggingface",
                usage=usage,
            )
            any_ok = True
            if isinstance(raw_models, list):
                for item in raw_models:
                    if not isinstance(item, Mapping):
                        continue
                    model_id = clean_text(item.get("id") or item.get("modelId"))
                    if not model_id:
                        continue
                    tags = [str(t) for t in (item.get("tags") or []) if t]
                    if not _matches_project(
                        f"{model_id} {' '.join(tags)}",
                        method_name=method_name,
                        paper_title=paper_title,
                        extra_keywords=extra_keywords,
                    ):
                        continue
                    models.append(
                        {
                            "id": model_id,
                            "url": f"https://huggingface.co/{quote(model_id, safe='/')}",
                            "downloads": int(item.get("downloads") or 0),
                            "likes": int(item.get("likes") or 0),
                            "pipeline_tag": clean_text(item.get("pipeline_tag")),
                            "last_modified": clean_text(item.get("lastModified")),
                        }
                    )
        except CiteAgentError as exc:
            warnings.append(f"HuggingFace models lookup failed: {exc.message}")

        # Datasets
        try:
            raw_datasets = await self._http_json(
                f"{base}/datasets",
                params={
                    "search": query,
                    "sort": "downloads",
                    "direction": -1,
                    "limit": min(max(limit * 2, 10), 25),
                },
                headers=headers,
                provider_name="huggingface",
                usage=usage,
            )
            any_ok = True
            if isinstance(raw_datasets, list):
                for item in raw_datasets:
                    if not isinstance(item, Mapping):
                        continue
                    ds_id = clean_text(item.get("id"))
                    if not ds_id:
                        continue
                    tags = [str(t) for t in (item.get("tags") or []) if t]
                    if not _matches_project(
                        f"{ds_id} {' '.join(tags)}",
                        method_name=method_name,
                        paper_title=paper_title,
                        extra_keywords=extra_keywords,
                    ):
                        continue
                    datasets.append(
                        {
                            "id": ds_id,
                            "url": f"https://huggingface.co/datasets/{quote(ds_id, safe='/')}",
                            "downloads": int(item.get("downloads") or 0),
                            "likes": int(item.get("likes") or 0),
                            "last_modified": clean_text(item.get("lastModified")),
                        }
                    )
        except CiteAgentError as exc:
            warnings.append(f"HuggingFace datasets lookup failed: {exc.message}")

        # Spaces
        try:
            raw_spaces = await self._http_json(
                f"{base}/spaces",
                params={
                    "search": query,
                    "sort": "likes",
                    "direction": -1,
                    "limit": min(max(limit * 2, 10), 25),
                },
                headers=headers,
                provider_name="huggingface",
                usage=usage,
            )
            any_ok = True
            if isinstance(raw_spaces, list):
                for item in raw_spaces:
                    if not isinstance(item, Mapping):
                        continue
                    sp_id = clean_text(item.get("id"))
                    if not sp_id:
                        continue
                    tags = [str(t) for t in (item.get("tags") or []) if t]
                    if not _matches_project(
                        f"{sp_id} {' '.join(tags)}",
                        method_name=method_name,
                        paper_title=paper_title,
                        extra_keywords=extra_keywords,
                    ):
                        continue
                    spaces.append(
                        {
                            "id": sp_id,
                            "url": f"https://huggingface.co/spaces/{quote(sp_id, safe='/')}",
                            "likes": int(item.get("likes") or 0),
                            "sdk": clean_text(item.get("sdk")),
                            "last_modified": clean_text(item.get("lastModified")),
                        }
                    )
        except CiteAgentError as exc:
            warnings.append(f"HuggingFace spaces lookup failed: {exc.message}")

        if not any_ok:
            return None

        return {
            "models": models[:limit],
            "datasets": datasets[:limit],
            "spaces": spaces[:limit],
            "models_count": len(models),
            "datasets_count": len(datasets),
            "spaces_count": len(spaces),
            "total_model_downloads": sum(int(m["downloads"]) for m in models),
            "total_dataset_downloads": sum(int(d["downloads"]) for d in datasets),
            "total_space_likes": sum(int(s["likes"]) for s in spaces),
        }

    async def _query_hackernews(
        self,
        *,
        query: str,
        method_name: str | None,
        paper_title: str,
        extra_keywords: list[str],
        limit: int,
        warnings: list[str],
        usage: list[ProviderUsage],
    ) -> list[dict[str, Any]] | None:
        config = getattr(self.runtime, "config", None)
        base = str(
            getattr(config, "hn_api_base", "https://hn.algolia.com/api/v1")
            or "https://hn.algolia.com/api/v1"
        ).rstrip("/")
        try:
            payload = await self._http_json(
                f"{base}/search",
                params={
                    "query": query,
                    "tags": "story",
                    "hitsPerPage": min(max(limit * 2, 10), 20),
                },
                provider_name="hackernews",
                usage=usage,
            )
        except CiteAgentError as exc:
            warnings.append(f"Hacker News search failed: {exc.message}")
            return None

        hits = payload.get("hits") if isinstance(payload, Mapping) else []
        results: list[dict[str, Any]] = []
        for hit in hits or []:
            if not isinstance(hit, Mapping):
                continue
            title = clean_text(hit.get("title") or hit.get("story_title")) or ""
            url = clean_text(hit.get("url") or hit.get("story_url")) or ""
            object_id = clean_text(hit.get("objectID"))
            if not title or not object_id:
                continue
            if not _matches_project(
                f"{title} {url}",
                method_name=method_name,
                paper_title=paper_title,
                extra_keywords=extra_keywords,
            ):
                continue
            results.append(
                {
                    "title": title,
                    "url": url or f"https://news.ycombinator.com/item?id={object_id}",
                    "hn_url": f"https://news.ycombinator.com/item?id={object_id}",
                    "points": int(hit.get("points") or 0),
                    "num_comments": int(hit.get("num_comments") or 0),
                    "created_at": clean_text(hit.get("created_at")),
                }
            )
        results.sort(key=lambda item: (-item["points"], -item["num_comments"], item["title"]))
        return results[:limit]


__all__ = [
    "ECOSYSTEM_CAVEAT_ZH",
    "EcosystemImpactAnalyzer",
    "extract_method_name",
]
