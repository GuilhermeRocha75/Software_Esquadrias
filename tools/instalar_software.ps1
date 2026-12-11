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

function Test-PythonRuntime($exe, [string[]]$selectors = @()) {
    # Windows PowerShell 5.1 can treat launcher diagnostics on stderr as errors.
    # A missing candidate is expected during discovery.
    $ErrorActionPreference = 'Continue'
    $path = & $exe @selectors -c 'import sys; print(sys.executable) if (3,11) <= sys.version_info[:2] <= (3,14) else sys.exit(1)' 2>$null
    if ($LASTEXITCODE -eq 0 -and $path -and (Test-Path -LiteralPath $path -PathType Leaf)) { return $path }
}

function Find-Python {
    $candidates = @((Get-Command python.exe -All -ErrorAction SilentlyContinue).Source)
    foreach ($tag in '312','313','314','311') {
        $candidates += "$env:LocalAppData\Programs\Python\Python$tag\python.exe"
        $candidates += "$env:ProgramFiles\Python$tag\python.exe"
    }
    foreach ($exe in $candidates) {
        if ($exe -and $exe -notlike '*\Microsoft\WindowsApps\python.exe' -and (Test-Path -LiteralPath $exe -PathType Leaf)) {
            $found = Test-PythonRuntime $exe
            if ($found) { return $found }
        }
    }
    $launcher = Get-Command py.exe -ErrorAction SilentlyContinue
    if ($launcher) {
        foreach ($version in '-3.12','-3.13','-3.14','-3.11') {
            $found = Test-PythonRuntime $launcher.Source @($version)
            if ($found) { return $found }
        }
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
        Write-Host 'Instalando Python 3.12 pelo winget...'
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
    if ($env:DATABASE_URL) {
        & "$PSScriptRoot\iniciar_software.ps1"
        exit $LASTEXITCODE
    }

    $port = $env:ESQUADRIAS_PG_PORT
    if (-not $port) {
        $port = Read-Host 'Porta do PostgreSQL local (Enter para 5042)'
        if (-not $port) { $port = '5042' }
    }
    if ($port -notmatch '^\d{1,5}$' -or [int]$port -lt 1 -or [int]$port -gt 65535) { throw 'Porta invalida.' }
    $env:ESQUADRIAS_PG_PORT = $port
    function Test-LocalPostgres {
        & .\.venv\Scripts\python.exe -c "import sys,psycopg; sys.exit(int(psycopg.pq.PGconn.ping(('host=127.0.0.1 port='+sys.argv[1]+' connect_timeout=2').encode()) != psycopg.pq.Ping.OK))" $port
        return $LASTEXITCODE -eq 0
    }
    if (-not (Test-LocalPostgres)) {
        $services = @(Get-Service -Name 'postgresql*' -ErrorAction SilentlyContinue)
        if ($services.Count -eq 0) {
            Write-Host "Instalando PostgreSQL 16. No assistente, selecione PostgreSQL Server, defina a senha de postgres e use a porta $port."
            if (-not (Get-Command winget.exe -ErrorAction SilentlyContinue)) { throw 'Instale o Instalador de Aplicativo da Microsoft para disponibilizar o winget.' }
            & winget.exe install --exact --id PostgreSQL.PostgreSQL.16 --source winget --interactive --accept-package-agreements --accept-source-agreements
            if ($LASTEXITCODE -ne 0) { throw 'A instalacao do PostgreSQL nao foi concluida.' }
        } elseif ($services.Count -eq 1 -and $services[0].Status -eq 'Stopped') {
            Start-Process powershell.exe -Verb RunAs -Wait -ArgumentList "-NoProfile -Command Start-Service -Name '$($services[0].Name)'"
        }
        if (-not (Test-LocalPostgres)) { throw "PostgreSQL indisponivel na porta $port. Confira a porta e o servico da instalacao e execute novamente." }
    }
    [Environment]::SetEnvironmentVariable('ESQUADRIAS_PG_PORT', $port, 'User')
    & "$PSScriptRoot\iniciar_teste_banco.ps1"
    exit $LASTEXITCODE
} catch {
    [Console]::Error.WriteLine($_.Exception.Message)
    exit 1
}
