$ErrorActionPreference = 'Stop'
Push-Location (Join-Path $PSScriptRoot '..')
try {
    & python -m scripts.aws_stack destroy @args
    $result = $LASTEXITCODE
} finally {
    Pop-Location
}
exit $result
