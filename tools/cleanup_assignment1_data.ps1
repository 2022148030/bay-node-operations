$ErrorActionPreference = 'Stop'
$taskRoot = (Resolve-Path -LiteralPath (Join-Path $PSScriptRoot '..')).Path
$taskRuns = @('20261107-183214', 'assignment1-wsl-20261107-232834')
$taskAllowedRoot = [IO.Path]::GetFullPath((Join-Path $taskRoot 'data\hoodi'))
$taskRecords = @()

foreach ($taskRun in $taskRuns) {
    $taskManifestPath = Join-Path $taskRoot ('.local\hoodi\' + $taskRun + '\run.json')
    $taskManifest = Get-Content -LiteralPath $taskManifestPath -Encoding utf8 -Raw | ConvertFrom-Json
    if (-not $taskManifest.stopped_utc) { throw ('Run has not stopped: ' + $taskRun) }
    foreach ($taskClient in @('geth', 'prysm')) {
        if ($taskManifest.shutdown.$taskClient.returncode -ne 0) { throw ('Client did not exit normally: ' + $taskRun + '/' + $taskClient) }
        $taskCandidate = Join-Path $taskAllowedRoot ($taskRun + '\' + $taskClient)
        if (-not (Test-Path -LiteralPath $taskCandidate)) {
            $taskRecords += [PSCustomObject]@{Run=$taskRun; Client=$taskClient; Status='already_absent'; Bytes=0}
            continue
        }
        $taskResolved = (Resolve-Path -LiteralPath $taskCandidate).Path
        if (-not $taskResolved.StartsWith($taskAllowedRoot + '\', [StringComparison]::OrdinalIgnoreCase)) { throw 'Target escaped the allowed node-data directory' }
        if ($taskResolved -ne [IO.Path]::GetFullPath($taskCandidate)) { throw 'Target did not resolve to the exact expected directory' }
        $taskItem = Get-Item -LiteralPath $taskResolved -Force
        if ($taskItem.Attributes -band [IO.FileAttributes]::ReparsePoint) { throw 'Refusing to traverse a reparse point' }
        $taskChildren = @(Get-ChildItem -LiteralPath $taskResolved -Recurse -Force)
        if (@($taskChildren | Where-Object { $_.Attributes -band [IO.FileAttributes]::ReparsePoint }).Count -gt 0) { throw 'Refusing to delete data containing a reparse point' }
        $taskBytes = ($taskChildren | Where-Object { -not $_.PSIsContainer } | Measure-Object -Property Length -Sum).Sum
        Remove-Item -LiteralPath $taskResolved -Recurse -Force
        if (Test-Path -LiteralPath $taskResolved) { throw ('Data deletion failed: ' + $taskResolved) }
        $taskRecords += [PSCustomObject]@{Run=$taskRun; Client=$taskClient; Status='removed'; Bytes=$taskBytes}
    }
}
$taskEvidence = Join-Path $taskRoot 'evidence\week01\assignment1-wsl-20261107-232834\cleanup.json'
$taskRecords | ConvertTo-Json -Depth 4 | Set-Content -LiteralPath $taskEvidence -Encoding utf8
$taskRecords | Format-Table -AutoSize
