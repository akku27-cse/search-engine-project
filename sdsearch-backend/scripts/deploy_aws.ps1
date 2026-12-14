# Pass --redis enabled to use the stack's Upstash SecureString parameters.
$ErrorActionPreference = 'Stop'
Push-Location (Join-Path $PSScriptRoot '..')
try {
    & python -m scripts.aws_stack deploy @args
    $result = $LASTEXITCODE
} finally {
    Pop-Location
}
exit $result
