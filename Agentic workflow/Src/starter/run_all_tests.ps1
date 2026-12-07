<#
.SYNOPSIS
Run the complete Agentic Workflow test suite for Phase 1 and Phase 2.

.DESCRIPTION
The runner executes the deterministic validation checks, then runs the Phase 1
agent test runner and the Phase 2 workflow test runner. Each phase saves its
own UTF-8 terminal evidence.

.EXAMPLE
powershell -ExecutionPolicy Bypass -File .\run_all_tests.ps1

.EXAMPLE
powershell -ExecutionPolicy Bypass -File .\run_all_tests.ps1 -PythonPath "C:\Python313\python.exe"

.EXAMPLE
powershell -ExecutionPolicy Bypass -File .\run_all_tests.ps1 -SkipMockedValidation
#>

[CmdletBinding()]
param(
    [string]$PythonPath = "",
    [switch]$NoDependencyCheck,
    [switch]$SkipMockedValidation
)

$ErrorActionPreference = "Stop"
$env:PYTHONIOENCODING = "utf-8"
[Console]::OutputEncoding = [System.Text.Encoding]::UTF8
$OutputEncoding = [System.Text.Encoding]::UTF8
$starterDir = $PSScriptRoot
$phase1Runner = Join-Path $starterDir "phase_1\run_phase1_tests.ps1"
$phase2Runner = Join-Path $starterDir "phase_2\run_phase2_tests.ps1"
$validationDir = Join-Path $starterDir "..\validation"

if (-not (Test-Path -LiteralPath $phase1Runner)) {
    throw "Phase 1 runner not found: $phase1Runner"
}
if (-not (Test-Path -LiteralPath $phase2Runner)) {
    throw "Phase 2 runner not found: $phase2Runner"
}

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
        (Join-Path $starterDir ".venv\Scripts\python.exe"),
        (Join-Path $starterDir "..\.venv\Scripts\python.exe")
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

$python = Resolve-PythonExecutable -RequestedPath $PythonPath
$childArguments = @{}
if ($PythonPath) {
    $childArguments.PythonPath = $PythonPath
}
if ($NoDependencyCheck) {
    $childArguments.NoDependencyCheck = $true
}

Write-Host "Agentic Workflow complete test suite"
Write-Host "Python: $python"
Write-Host ""

$validationFailures = 0
if (-not $SkipMockedValidation -and (Test-Path -LiteralPath $validationDir)) {
    Write-Host "=== Deterministic validation checks ==="
    $validationTests = @(
        "test_phase1_agents.py",
        "test_phase2_workflow.py",
        "test_rag_roundtrip.py",
        "test_evaluation_agent.py",
        "test_workflow_alternate_prompts.py",
        "test_workflow_resilience.py"
    )
    foreach ($test in $validationTests) {
        $testPath = Join-Path $validationDir $test
        if (-not (Test-Path -LiteralPath $testPath)) {
            Write-Host "SKIP: $test not found"
            continue
        }

        $output = & $python $testPath 2>&1
        $exitCode = $LASTEXITCODE
        if ($exitCode -eq 0) {
            Write-Host "PASS: $test"
        }
        else {
            $validationFailures++
            Write-Host "FAIL: $test (exit $exitCode)"
            $output | Select-Object -Last 25 | ForEach-Object { Write-Host $_ }
        }
    }
    Write-Host ""
}
elseif ($SkipMockedValidation) {
    Write-Host "Deterministic validation checks skipped."
    Write-Host ""
}
else {
    Write-Host "Deterministic validation directory not found; skipping."
    Write-Host ""
}

Write-Host "=== Phase 1 ==="
$phase1Exit = 1
try {
    & $phase1Runner @childArguments
    $phase1Exit = $LASTEXITCODE
}
catch {
    Write-Host "Phase 1 runner failed: $($_.Exception.Message)"
    $phase1Exit = 1
}

Write-Host ""
Write-Host "=== Phase 2 ==="
$phase2Exit = 1
try {
    & $phase2Runner @childArguments
    $phase2Exit = $LASTEXITCODE
}
catch {
    Write-Host "Phase 2 runner failed: $($_.Exception.Message)"
    $phase2Exit = 1
}

Write-Host ""
Write-Host "=== Complete suite summary ==="
Write-Host "Deterministic validation failures: $validationFailures"
Write-Host "Phase 1 exit code: $phase1Exit"
Write-Host "Phase 2 exit code: $phase2Exit"

if ($validationFailures -gt 0 -or $phase1Exit -ne 0 -or $phase2Exit -ne 0) {
    Write-Host "COMPLETE TEST SUITE FAILED"
    exit 1
}

Write-Host "COMPLETE TEST SUITE PASSED"
exit 0
