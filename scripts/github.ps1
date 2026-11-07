# Reuse the existing GitHub login in WSL Ubuntu without copying its token.
$taskProjectRoot = Split-Path -Parent $PSScriptRoot
& wsl -d Ubuntu --cd $taskProjectRoot -- gh @args
if ($LASTEXITCODE -ne 0) { throw ('GitHub CLI exited with code ' + $LASTEXITCODE) }
