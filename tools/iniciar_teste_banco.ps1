$ErrorActionPreference = 'Stop'
Set-Location (Join-Path $PSScriptRoot '..')
$python = '.\.venv\Scripts\python.exe'
if (!(Test-Path $python)) { throw 'Execute primeiro INSTALAR_SOFTWARE.bat.' }
& $python -m pip install -r api/requirements.txt --disable-pip-version-check
if ($LASTEXITCODE) { throw 'Falha ao instalar dependencias da API.' }
$dir = Join-Path $env:LOCALAPPDATA 'SoftwareEsquadrias\PostgreSQL'
New-Item -ItemType Directory -Force $dir | Out-Null
$key = Join-Path $dir 'demo.credential'
if (!(Test-Path $key)) {
    $secret = ConvertTo-SecureString ([Guid]::NewGuid().ToString('N')) -AsPlainText -Force
    $encrypted = ConvertFrom-SecureString $secret
    $stream = [IO.File]::Open($key, 'CreateNew', 'Write', 'None')
    try {
        $bytes = [Text.Encoding]::ASCII.GetBytes($encrypted)
        $stream.Write($bytes, 0, $bytes.Length)
    } finally { $stream.Dispose() }
}
$secret = ConvertTo-SecureString (Get-Content -Raw $key)
$credential = New-Object System.Management.Automation.PSCredential('esquadrias_demo_app', $secret)
$port = 5432
if ($env:ESQUADRIAS_PG_PORT) { $port = [int]$env:ESQUADRIAS_PG_PORT }
Write-Host "Preparando o PostgreSQL nativo em 127.0.0.1:$port..."
$env:ESQUADRIAS_LOCAL_PASSWORD = $credential.GetNetworkCredential().Password
try {
    & $python database/local_windows.py
    if ($LASTEXITCODE) { throw 'Confira a mensagem do PostgreSQL acima.' }
    $env:DATABASE_URL = "postgresql://esquadrias_demo_app:${env:ESQUADRIAS_LOCAL_PASSWORD}@127.0.0.1:$port/esquadrias_demo"
} finally { Remove-Item Env:ESQUADRIAS_LOCAL_PASSWORD }
& .\tools\iniciar_software.ps1
