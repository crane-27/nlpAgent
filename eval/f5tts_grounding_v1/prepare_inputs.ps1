param(
    [string]$OutputDirectory = (Join-Path $PSScriptRoot '../../cache/f5tts_grounding_v1'),
    [string]$BenchmarkDirectory = $PSScriptRoot
)

$ErrorActionPreference = 'Stop'
$casePath = Join-Path $BenchmarkDirectory 'cases.jsonl'
$cases = Get-Content -LiteralPath $casePath -Encoding UTF8 | ForEach-Object { ConvertFrom-Json -InputObject $_ }
$pdfLock = @{}
Get-Content -LiteralPath (Join-Path $BenchmarkDirectory 'pdf-lock.jsonl') -Encoding UTF8 | ForEach-Object {
    $entry = ConvertFrom-Json -InputObject $_
    $pdfLock[$entry.sample_id] = $entry
}
$utf8 = [Text.UTF8Encoding]::new($false)
$null = New-Item -ItemType Directory -Path $OutputDirectory -Force
$outputPath = (Resolve-Path -LiteralPath $OutputDirectory).Path

$downloads = foreach ($sample in $cases) {
    foreach ($asset in @(@{ extension = 'html'; url = $sample.citing.abstract_url }, @{ extension = 'pdf'; url = $sample.citing.pdf_url })) {
        $path = Join-Path $outputPath ($sample.sample_id + '.' + $asset.extension)
        if (-not (Test-Path -LiteralPath $path -PathType Leaf)) {
            [pscustomobject]@{ path = $path; url = $asset.url }
        }
    }
}

if ($downloads) {
    $curlArgs = @('--parallel', '--parallel-max', '6', '--fail', '--silent', '--show-error', '--location', '--max-time', '60', '--retry', '1', '--remove-on-error')
    foreach ($asset in $downloads) {
        $curlArgs += @('--output', $asset.path, $asset.url)
    }
    & curl.exe @curlArgs
    if ($LASTEXITCODE -ne 0) {
        throw 'One or more sources failed to download. Rerun to retry missing files.'
    }
}

$snapshots = [Collections.Generic.List[string]]::new()
$inputs = foreach ($sample in $cases) {
    $abstractPath = Join-Path $outputPath ($sample.sample_id + '.html')
    $pdfPath = Join-Path $outputPath ($sample.sample_id + '.pdf')
    $html = [IO.File]::ReadAllText($abstractPath, $utf8)
    $publisher = ([uri]$sample.citing.abstract_url).Host
    $pattern = switch ($publisher) {
        'arxiv.org' { '<meta\s+name="citation_abstract"\s+content="(?<text>[^"]+)"' }
        'www.isca-archive.org' { '<div\s+id="abstract"[^>]*>(?<text>.*?)</div>' }
        'aclanthology.org' { '<div\s+class="card-body acl-abstract"[^>]*>(?<text>.*?)</div>' }
        default { throw "Unsupported abstract source $publisher." }
    }
    $raw = [regex]::Match($html, $pattern, 'IgnoreCase, Singleline').Groups['text'].Value
    $abstract = ([Net.WebUtility]::HtmlDecode(($raw -replace '<[^>]+>', ' ')) -replace '\s+', ' ').Trim()
    if ($abstract.Length -lt 100) {
        throw "Abstract extraction failed for $($sample.sample_id)."
    }

    $stream = [IO.File]::OpenRead($pdfPath)
    try {
        $signature = [byte[]]::new(5)
        $length = $stream.Read($signature, 0, $signature.Length)
        if ($length -ne 5 -or [Text.Encoding]::ASCII.GetString($signature) -ne '%PDF-') {
            throw "Expected a PDF for $($sample.sample_id)."
        }
    } finally {
        $stream.Dispose()
    }

    $pdfHash = (Get-FileHash -LiteralPath $pdfPath -Algorithm SHA256).Hash.ToLowerInvariant()
    $locked = $pdfLock[$sample.sample_id]
    if (-not $locked -or $locked.version -cne $sample.citing.version -or $locked.pdf_sha256 -cne $pdfHash) {
        throw "PDF version or SHA-256 mismatch for $($sample.sample_id)."
    }

    $snapshot = [ordered]@{
        sample_id = $sample.sample_id
        version = $sample.citing.version
        pdf_file = [IO.Path]::GetFileName($pdfPath)
        pdf_sha256 = $pdfHash
    }
    $snapshots.Add(($snapshot | ConvertTo-Json -Compress))

    [ordered]@{
        sample_id = $sample.sample_id
        target = $sample.target
        citing = [ordered]@{ paper_id = $sample.citing.paper_id; title = $sample.citing.title; version = $sample.citing.version; abstract = $abstract }
        claims = $sample.claims
    } | ConvertTo-Json -Depth 8 -Compress
}

[IO.File]::WriteAllLines((Join-Path $outputPath 'abstract_inputs.jsonl'), [string[]]$inputs, $utf8)
[IO.File]::WriteAllLines((Join-Path $outputPath 'fulltext_manifest.jsonl'), $snapshots, $utf8)
Write-Output "Prepared $($cases.Count) samples in $outputPath."
