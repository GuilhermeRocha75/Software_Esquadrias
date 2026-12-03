$ErrorActionPreference = 'Stop'
Set-Location (Join-Path $PSScriptRoot '..')

function Install-PackageFromWinget($id) {
    if (-not (Get-Command winget.exe -ErrorAction SilentlyContinue)) {
        throw 'Instale ou atualize o Instalador de Aplicativo da Microsoft Store e execute novamente.'
    }
    & winget.exe install --exact --id $id --source winget --accept-package-agreements --accept-source-agreements
    if ($LASTEXITCODE -ne 0) { throw "Falha ao instalar $id (codigo $LASTEXITCODE)." }
    $env:Path = [Environment]::GetEnvironmentVariable('Path','Machine') + ';' + [Environment]::GetEnvironmentVariable('Path','User') + ';' + $env:Path
}

function Find-Python {
    foreach ($exe in @('py.exe', 'python.exe', "$env:LocalAppData\Programs\Python\Python312\python.exe")) {
        $command = Get-Command $exe -ErrorAction SilentlyContinue
        if (-not $command -or $command.Source -like '*\Microsoft\WindowsApps\python.exe') { continue }
        $selector = @()
        if ($exe -eq 'py.exe') { $selector = @('-3.12') }
        $path = & $command.Source @selector -c 'import sys; print(sys.executable) if (3,11) <= sys.version_info[:2] <= (3,14) else sys.exit(1)' 2>$null
        if ($LASTEXITCODE -eq 0 -and $path) { return $path }
    }
}

function Test-Node {
    if (-not (Get-Command node.exe -ErrorAction SilentlyContinue) -or -not (Get-Command npm.cmd -ErrorAction SilentlyContinue)) { return $false }
    & node.exe -e "const [m,n]=process.versions.node.split('.').map(Number);process.exit(+( !(m>22 || m===22 && n>=12 || m===20 && n>=19) ))"
    return $LASTEXITCODE -eq 0
}

try {
    $python = Find-Python
    if (-not $python) {
        Install-PackageFromWinget 'Python.Python.3.12'
        $python = Find-Python
    }
    if (-not $python) { throw 'Python nao localizado depois da instalacao.' }
    if (-not (Test-Node)) { Install-PackageFromWinget 'OpenJS.NodeJS.LTS' }
    if (-not (Test-Node)) { throw 'Node.js ou npm incompativel no PATH.' }
    & $python -m venv .venv
    if ($LASTEXITCODE) { throw 'Falha ao preparar o ambiente Python.' }
    & .\.venv\Scripts\python.exe -m pip install -r api\requirements.txt
    if ($LASTEXITCODE) { throw 'Falha ao instalar as bibliotecas da API.' }
    & npm.cmd ci --include=dev --prefix web
    if ($LASTEXITCODE) { throw 'Falha ao instalar as bibliotecas da interface.' }
    & .\.venv\Scripts\python.exe tools\restaurar_croquis.py
    if ($LASTEXITCODE) { throw 'Falha ao instalar os croquis.' }
    & "$PSScriptRoot\iniciar_software.ps1"
    exit $LASTEXITCODE
} catch {
    [Console]::Error.WriteLine($_.Exception.Message)
    exit 1
}
