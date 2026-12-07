<#
.SYNOPSIS
Run all seven Phase 1 agent test scripts and save UTF-8 terminal evidence.

.DESCRIPTION
The runner checks the Python environment and API key, executes each Phase 1
script, writes its output to phase_1\outputs, and verifies that the expected
evidence markers are present.

.EXAMPLE
powershell -ExecutionPolicy Bypass -File .\run_phase1_tests.ps1

.EXAMPLE
powershell -ExecutionPolicy Bypass -File .\run_phase1_tests.ps1 -PythonPath "C:\Python313\python.exe"
#>

[CmdletBinding()]
param(
    [string]$PythonPath = "",
    [switch]$NoDependencyCheck
)

$ErrorActionPreference = "Stop"
$env:PYTHONIOENCODING = "utf-8"
[Console]::OutputEncoding = [System.Text.Encoding]::UTF8
$OutputEncoding = [System.Text.Encoding]::UTF8
$scriptDir = $PSScriptRoot
$outputDir = Join-Path $scriptDir "outputs"
$requirementsPath = Join-Path $scriptDir "..\..\requirements.txt"

function Resolve-PythonExecutable {
    param([string]$RequestedPath)

    if ($RequestedPath) {
        if (Test-Path -LiteralPath $RequestedPath) {
            return (Resolve-Path -LiteralPath $RequestedPath).Path
        }
        $command = Get-Command $RequestedPath -ErrorAction SilentlyContinue
        if ($command) {
            return $command.Source
        }
        throw "Python executable not found: $RequestedPath"
    }

    $candidates = @(
        (Join-Path $scriptDir ".venv\Scripts\python.exe"),
        (Join-Path $scriptDir "..\..\.venv\Scripts\python.exe")
    )
    if ($env:VIRTUAL_ENV) {
        $candidates += (Join-Path $env:VIRTUAL_ENV "Scripts\python.exe")
    }

    foreach ($candidate in $candidates) {
        if (Test-Path -LiteralPath $candidate) {
            return (Resolve-Path -LiteralPath $candidate).Path
        }
    }

    $command = Get-Command python -ErrorAction SilentlyContinue
    if ($command) {
        return $command.Source
    }

    throw "Python was not found. Install Python 3.11+ or pass -PythonPath."
}

function Assert-ApiKeyLoads {
    param([string]$Python)

    $checkScript = @'
import os
from pathlib import Path
from dotenv import load_dotenv

base = Path(os.environ["PHASE_TEST_DIR"])
for candidate in (base / ".env", base.parent.parent / ".env"):
    if candidate.exists():
        load_dotenv(candidate)
        break

raise SystemExit(0 if os.getenv("OPENAI_API_KEY") else 1)
'@

    $tempCheck = Join-Path ([System.IO.Path]::GetTempPath()) (
        "phase1_env_check_" + [guid]::NewGuid().ToString("N") + ".py"
    )
    $env:PHASE_TEST_DIR = $scriptDir
    try {
        Set-Content -LiteralPath $tempCheck -Value $checkScript -Encoding UTF8
        & $Python $tempCheck 2>&1 | Out-Null
        if ($LASTEXITCODE -ne 0) {
            throw "OPENAI_API_KEY is not set. Configure phase_1\.env, Src\.env, or the environment."
        }
    }
    finally {
        Remove-Item Env:\PHASE_TEST_DIR -ErrorAction SilentlyContinue
        Remove-Item -LiteralPath $tempCheck -ErrorAction SilentlyContinue
    }
}

function Test-OutputMarkers {
    param(
        [string]$OutputPath,
        [string[]]$Markers
    )

    $text = Get-Content -LiteralPath $OutputPath -Raw -Encoding UTF8
    foreach ($marker in $Markers) {
        if (-not $text.Contains($marker)) {
            throw "Missing expected marker '$marker' in $OutputPath"
        }
    }
}

$python = Resolve-PythonExecutable -RequestedPath $PythonPath
Write-Host "Phase 1 test runner"
Write-Host "Python: $python"

if (-not $NoDependencyCheck) {
    & $python -c "import openai, pandas, numpy, dotenv" 2>&1 | Out-Null
    if ($LASTEXITCODE -ne 0) {
        throw "Missing dependencies. Install them with: `"$python`" -m pip install -r `"$requirementsPath`""
    }
}

Assert-ApiKeyLoads -Python $python
New-Item -ItemType Directory -Force -Path $outputDir | Out-Null

$tests = @(
    @{
        Script = "direct_prompt_agent.py"
        Markers = @("Prompt:", "Response:", "Knowledge source:")
    },
    @{
        Script = "augmented_prompt_agent.py"
        Markers = @("Prompt:", "Response:", "Explanation:")
    },
    @{
        Script = "knowledge_augmented_prompt_agent.py"
        Markers = @("Prompt:", "Response:", "Knowledge check:")
    },
    @{
        Script = "rag_knowledge_prompt_agent.py"
        Markers = @("Knowledge chunks:", "Prompt:", "Response:", "Knowledge check:")
    },
    @{
        Script = "evaluation_agent.py"
        Markers = @("Final evaluation result:", "Result keys:")
    },
    @{
        Script = "routing_agent.py"
        Markers = @("Routed response:", "[Router] Best agent:")
    },
    @{
        Script = "action_planning_agent.py"
        Markers = @("Extracted steps:", "1.")
    }
)

$results = @()
$failureCount = 0

foreach ($test in $tests) {
    $scriptPath = Join-Path $scriptDir $test.Script
    $outputName = [System.IO.Path]::GetFileNameWithoutExtension($test.Script) + ".txt"
    $outputPath = Join-Path $outputDir $outputName

    Write-Host ""
    Write-Host "=== $($test.Script) ==="

    $output = & $python $scriptPath 2>&1
    $exitCode = $LASTEXITCODE
    $output | Set-Content -LiteralPath $outputPath -Encoding UTF8

    $status = "PASS"
    $detail = "exit 0"

    if ($exitCode -ne 0) {
        $status = "FAIL"
        $detail = "exit $exitCode"
        $failureCount++
        Write-Host "FAILED with exit code $exitCode"
        $output | Select-Object -Last 25 | ForEach-Object { Write-Host $_ }
    }
    else {
        try {
            Test-OutputMarkers -OutputPath $outputPath -Markers $test.Markers
            Write-Host "PASS: $outputPath"
        }
        catch {
            $status = "FAIL"
            $detail = $_.Exception.Message
            $failureCount++
            Write-Host "FAILED: $detail"
        }
    }

    $results += [PSCustomObject]@{
        Script = $test.Script
        Status = $status
        Detail = $detail
        Output = $outputPath
    }
}

$summaryPath = Join-Path $outputDir "phase1_test_summary.txt"
$summary = @()
$summary += "Phase 1 test summary"
$summary += "Timestamp: $(Get-Date -Format 'yyyy-MM-dd HH:mm:ss')"
$summary += "Python: $python"
$summary += ""
foreach ($result in $results) {
    $summary += "$($result.Status)  $($result.Script)  $($result.Detail)"
}
$summary += ""
$summary += "Failures: $failureCount"
$summary | Set-Content -LiteralPath $summaryPath -Encoding UTF8

Write-Host ""
Write-Host "Summary: $summaryPath"
if ($failureCount -gt 0) {
    Write-Host "PHASE 1 TESTS FAILED: $failureCount test(s) failed."
    exit 1
}

Write-Host "ALL PHASE 1 TESTS PASSED"
exit 0
