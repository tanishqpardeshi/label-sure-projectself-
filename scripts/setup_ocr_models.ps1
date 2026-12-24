<#
.SYNOPSIS
Download and SHA-256 verify official PaddleOCR PP-OCRv4 CPU inference models.
License: Apache-2.0 (https://github.com/PaddlePaddle/PaddleOCR)
Run ahead of time; LabelSure never downloads models during analysis requests.
#>
param(
    [string]$TargetDir = $(if ($env:PADDLE_MODEL_DIR) { $env:PADDLE_MODEL_DIR } else { ".local\models\paddle" })
)

$ErrorActionPreference = "Stop"
$TempDir = Join-Path ([System.IO.Path]::GetTempPath()) ("labelsure-paddle-" + [Guid]::NewGuid().ToString("N"))
New-Item -ItemType Directory -Force -Path $TempDir | Out-Null

$Models = @(
    @{ Name = "ch_PP-OCRv4_det_infer";          Url = "https://paddleocr.bj.bcebos.com/PP-OCRv4/chinese/ch_PP-OCRv4_det_infer.tar";             Sha256 = "5f7217e0a89612e2f80d62f3c99a8bf5f7ae9cdc1ffd706be7dde07765627edf"; Dest = "det" },
    @{ Name = "en_PP-OCRv4_rec_infer";          Url = "https://paddleocr.bj.bcebos.com/PP-OCRv4/english/en_PP-OCRv4_rec_infer.tar";             Sha256 = "d5ae153a6fbdacd5776543d3194c4258154ed6f83467d55de1cc345f7dd20322"; Dest = "en\rec" },
    @{ Name = "devanagari_PP-OCRv4_rec_infer";  Url = "https://paddleocr.bj.bcebos.com/PP-OCRv4/multilingual/devanagari_PP-OCRv4_rec_infer.tar"; Sha256 = "3dc97c313ef1852abe768a0fba89e38be3f8745e5b0f6a48fb720746426f3576"; Dest = "devanagari\rec" },
    @{ Name = "ch_ppocr_mobile_v2.0_cls_infer"; Url = "https://paddleocr.bj.bcebos.com/dygraph_v2.0/ch/ch_ppocr_mobile_v2.0_cls_infer.tar";     Sha256 = "507352585040d035da3b1e6374694ad679a850acb0a36a8d0d47984176357717"; Dest = "cls" }
)

try {
    New-Item -ItemType Directory -Force -Path (Join-Path $TargetDir "en"), (Join-Path $TargetDir "devanagari") | Out-Null
    foreach ($m in $Models) {
        $Archive = Join-Path $TempDir ($m.Name + ".tar")
        Write-Host "Downloading $($m.Name)..."
        Invoke-WebRequest -Uri $m.Url -OutFile $Archive -UseBasicParsing
        $Actual = (Get-FileHash -Path $Archive -Algorithm SHA256).Hash.ToLowerInvariant()
        if ($Actual -ne $m.Sha256) {
            throw "SHA-256 mismatch for $($m.Name). Expected $($m.Sha256), got $Actual"
        }
        Write-Host "Verified $($m.Name) ($Actual)"
        tar -xf $Archive -C $TempDir
        $DestPath = Join-Path $TargetDir $m.Dest
        if (Test-Path $DestPath) { Remove-Item -Recurse -Force $DestPath }
        Move-Item (Join-Path $TempDir $m.Name) $DestPath
    }
    Get-ChildItem -Path $TargetDir -Recurse -Force -Filter "._*" | Remove-Item -Force
    Write-Host "PaddleOCR models staged and verified at: $TargetDir"
}
finally {
    if (Test-Path $TempDir) { Remove-Item -Recurse -Force $TempDir }
}
