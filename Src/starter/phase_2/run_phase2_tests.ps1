<#
.SYNOPSIS
Run the Phase 2 Email Router workflow and validate the consolidated plan.

.DESCRIPTION
The runner checks the Python environment and API key, executes
agentic_workflow.py, writes UTF-8 terminal evidence to phase_2\outputs, and
verifies the required user-story, product-feature, and engineering-task
sections.

.EXAMPLE
powershell -ExecutionPolicy Bypass -File .\run_phase2_tests.ps1

.EXAMPLE
powershell -ExecutionPolicy Bypass -File .\run_phase2_tests.ps1 -PythonPath "C:\Python313\python.exe"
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
for candidate in (base / ".env", base.parent / "phase_1" / ".env", base.parents[1] / ".env"):
    if candidate.exists():
        load_dotenv(candidate)
        break

raise SystemExit(0 if os.getenv("OPENAI_API_KEY") else 1)
'@

    $tempCheck = Join-Path ([System.IO.Path]::GetTempPath()) (
        "phase2_env_check_" + [guid]::NewGuid().ToString("N") + ".py"
    )
    $env:PHASE_TEST_DIR = $scriptDir
    try {
        Set-Content -LiteralPath $tempCheck -Value $checkScript -Encoding UTF8
        & $Python $tempCheck 2>&1 | Out-Null
        if ($LASTEXITCODE -ne 0) {
            throw "OPENAI_API_KEY is not set. Configure phase_2\.env, phase_1\.env, Src\.env, or the environment."
        }
    }
    finally {
        Remove-Item Env:\PHASE_TEST_DIR -ErrorAction SilentlyContinue
        Remove-Item -LiteralPath $tempCheck -ErrorAction SilentlyContinue
    }
}

function Get-SectionText {
    param(
        [string]$Text,
        [string]$StartMarker,
        [string]$EndMarker
    )

    $start = $Text.IndexOf($StartMarker)
    if ($start -lt 0) {
        return ""
    }

    $start += $StartMarker.Length
    $end = $Text.Length
    if ($EndMarker) {
        $next = $Text.IndexOf($EndMarker, $start)
        if ($next -ge 0) {
            $end = $next
        }
    }

    return $Text.Substring($start, $end - $start).Trim()
}

function Assert-PlanSection {
    param(
        [string]$Name,
        [string]$Content,
        [string[]]$Markers
    )

    if ($Content.Length -lt 20) {
        throw "The consolidated plan section '$Name' is empty."
    }
    foreach ($marker in $Markers) {
        if (-not $Content.Contains($marker)) {
            throw "The consolidated plan section '$Name' is missing '$marker'."
        }
    }
}

$python = Resolve-PythonExecutable -RequestedPath $PythonPath
Write-Host "Phase 2 test runner"
Write-Host "Python: $python"

if (-not $NoDependencyCheck) {
    & $python -c "import openai, pandas, numpy, dotenv" 2>&1 | Out-Null
    if ($LASTEXITCODE -ne 0) {
        throw "Missing dependencies. Install them with: `"$python`" -m pip install -r `"$requirementsPath`""
    }
}

Assert-ApiKeyLoads -Python $python
New-Item -ItemType Directory -Force -Path $outputDir | Out-Null

$workflowPath = Join-Path $scriptDir "agentic_workflow.py"
$outputPath = Join-Path $outputDir "agentic_workflow.txt"

Write-Host ""
Write-Host "=== agentic_workflow.py ==="

$output = & $python $workflowPath 2>&1
$exitCode = $LASTEXITCODE
$output | Set-Content -LiteralPath $outputPath -Encoding UTF8

if ($exitCode -ne 0) {
    Write-Host "FAILED with exit code $exitCode"
    $output | Select-Object -Last 40 | ForEach-Object { Write-Host $_ }
    Write-Host "PHASE 2 TEST FAILED"
    exit 1
}

$text = Get-Content -LiteralPath $outputPath -Raw -Encoding UTF8
$failures = @()

try {
    $requiredMarkers = @(
        "*** Consolidated Project Plan ***",
        "--- User Stories ---",
        "--- Product Features ---",
        "--- Engineering Tasks ---"
    )
    foreach ($marker in $requiredMarkers) {
        if (-not $text.Contains($marker)) {
            throw "Missing required output marker: $marker"
        }
    }

    if ($text -match "Traceback \(most recent call last\)") {
        throw "The workflow output contains a Python traceback."
    }
    if ($text -match "OPENAI_API_KEY is not set") {
        throw "The workflow did not load an API key."
    }
    if ($text -match "No output was generated for this section") {
        throw "At least one consolidated plan section is empty."
    }
    if ($text -match "Warning: the .* evaluation did not accept") {
        throw "At least one evaluator exhausted its interactions without accepting the response."
    }

    $planStart = $text.IndexOf("*** Consolidated Project Plan ***")
    $planText = $text.Substring($planStart)
    if ($planText -notmatch "Email Router") {
        throw "The consolidated plan does not mention the Email Router."
    }

    $stories = Get-SectionText -Text $planText -StartMarker "--- User Stories ---" -EndMarker "--- Product Features ---"
    $features = Get-SectionText -Text $planText -StartMarker "--- Product Features ---" -EndMarker "--- Engineering Tasks ---"
    $tasks = Get-SectionText -Text $planText -StartMarker "--- Engineering Tasks ---" -EndMarker ""

    Assert-PlanSection -Name "User Stories" -Content $stories -Markers @("As a", "I want", "so that")
    Assert-PlanSection -Name "Product Features" -Content $features -Markers @("Feature Name:", "Description:", "Key Functionality:", "User Benefit:")
    Assert-PlanSection -Name "Engineering Tasks" -Content $tasks -Markers @("Task ID:", "Task Title:", "Related User Story:", "Description:", "Acceptance Criteria:", "Estimated Effort:", "Dependencies:")

    $storyCount = ([regex]::Matches(
        $stories,
        "As an?\s+.+?I want\s+.+?so that\s+.+?(?=\r?\n\r?\n|\z)",
        [System.Text.RegularExpressions.RegexOptions]::Singleline
    )).Count
    $featureCount = ([regex]::Matches($features, "(?m)^Feature Name:")).Count
    $taskCount = ([regex]::Matches($tasks, "(?m)^Task ID:")).Count

    if ($storyCount -lt 3) {
        throw "Expected at least 3 user stories, found $storyCount."
    }
    if ($featureCount -lt 3) {
        throw "Expected at least 3 product features, found $featureCount."
    }
    if ($taskCount -lt 3) {
        throw "Expected at least 3 engineering tasks, found $taskCount."
    }

    Write-Host "PASS: $outputPath"
    Write-Host "User stories: $storyCount"
    Write-Host "Product features: $featureCount"
    Write-Host "Engineering tasks: $taskCount"
}
catch {
    $failures += $_.Exception.Message
    Write-Host "FAILED: $($_.Exception.Message)"
}

$summaryPath = Join-Path $outputDir "phase2_test_summary.txt"
$summary = @()
$summary += "Phase 2 test summary"
$summary += "Timestamp: $(Get-Date -Format 'yyyy-MM-dd HH:mm:ss')"
$summary += "Python: $python"
$summary += "Workflow exit code: $exitCode"
$summary += "Output: $outputPath"
$summary += ""
if ($failures.Count -eq 0) {
    $summary += "PASS  agentic_workflow.py"
    $summary += "User stories: $storyCount"
    $summary += "Product features: $featureCount"
    $summary += "Engineering tasks: $taskCount"
}
else {
    foreach ($failure in $failures) {
        $summary += "FAIL  $failure"
    }
}
$summary | Set-Content -LiteralPath $summaryPath -Encoding UTF8

Write-Host ""
Write-Host "Summary: $summaryPath"
if ($failures.Count -gt 0) {
    Write-Host "PHASE 2 TEST FAILED"
    exit 1
}

Write-Host "PHASE 2 TEST PASSED"
exit 0
