$ErrorActionPreference = 'Stop'
. (Join-Path $PSScriptRoot 'activate.ps1')
$taskChecks = @(
    @{ Name = 'kind'; Args = @('version') },
    @{ Name = 'kubectl'; Args = @('version', '--client') },
    @{ Name = 'kurtosis'; Args = @('version') },
    @{ Name = 'geth'; Args = @('version') },
    @{ Name = 'beacon-chain'; Args = @('--version') },
    @{ Name = 'go'; Args = @('version') },
    @{ Name = 'gh'; Args = @('--version') },
    @{ Name = 'docker'; Args = @('version') }
)
$taskFailures = @()
foreach ($taskCheck in $taskChecks) {
    Write-Host ("Checking " + $taskCheck.Name)
    $taskArguments = $taskCheck.Args
    & $taskCheck.Name @taskArguments
    if ($LASTEXITCODE -ne 0) { $taskFailures += $taskCheck.Name }
}
if ($taskFailures.Count -gt 0) { throw ('Tool checks failed: ' + ($taskFailures -join ', ')) }
Write-Host 'All tool checks passed.'
