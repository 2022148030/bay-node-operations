# Dot-source: . .\scripts\activate.ps1
$taskProjectRoot = Split-Path -Parent $PSScriptRoot
$taskToolPaths = @((Join-Path $taskProjectRoot 'tools\bin'), (Join-Path $taskProjectRoot 'tools\go\bin'))
$env:PATH = ($taskToolPaths -join ';') + ';' + $env:PATH
$env:GOPATH = Join-Path $taskProjectRoot '.local\gopath'
$env:GOCACHE = Join-Path $taskProjectRoot '.local\go-cache'
$env:KUBECONFIG = Join-Path $taskProjectRoot '.local\kube\config'
New-Item -ItemType Directory -Path (Split-Path -Parent $env:KUBECONFIG) -Force | Out-Null
Write-Host 'BAY tools activated for this PowerShell session.'
