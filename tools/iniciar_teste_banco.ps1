$ErrorActionPreference = 'Stop'
Set-Location (Join-Path $PSScriptRoot '..')
$python = '.\.venv\Scripts\python.exe'
if (!(Test-Path $python)) { throw 'Execute primeiro o instalador do software.' }
if (!(Get-Command docker -ErrorAction SilentlyContinue)) { throw 'Instale e inicie o Docker Desktop para o banco de teste.' }
Write-Host 'Verificando o mecanismo do Docker Desktop (ate 15 segundos)...'
& $python -c "import subprocess, sys; sys.exit(subprocess.run(['docker','info','--format','{{.ServerVersion}}'], timeout=15).returncode)"
if ($LASTEXITCODE) { throw 'O mecanismo Docker nao respondeu. Abra o Docker Desktop e confira a mensagem de inicializacao. O banco ainda nao foi iniciado.' }
$dir = '.private\banco-demo'
New-Item -ItemType Directory -Force $dir | Out-Null
$key = Join-Path $dir 'db-password'
if (!(Test-Path $key)) { [Guid]::NewGuid().ToString('N') | Set-Content -Encoding ascii $key }
$env:ESQUADRIAS_DEMO_PASSWORD = (Get-Content -Raw $key).Trim()
Write-Host 'Preparando PostgreSQL. Na primeira vez, a imagem precisa ser baixada.'
docker compose --progress plain -f database/compose.demo.yml up -d --wait --wait-timeout 90
if ($LASTEXITCODE) { throw 'Falha ao iniciar PostgreSQL. Confira o Docker Desktop e a porta 55432.' }
$env:DATABASE_URL = "postgresql://postgres:${env:ESQUADRIAS_DEMO_PASSWORD}@127.0.0.1:55432/esquadrias_demo"
& $python -m pip install -r api/requirements.txt
if ($LASTEXITCODE) { throw 'Falha ao instalar dependencias.' }
& $python database/setup.py --demo
if ($LASTEXITCODE) { throw 'Falha ao configurar a base de teste.' }
& .\tools\iniciar_software.ps1
