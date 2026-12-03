# Actualiza esta carpeta a la última versión del repositorio de GitHub (rama main). Doble clic en ACTUALIZAR.cmd.
# No toca la configuración (.env) ni las grabaciones. Si el banco estaba andando, lo apaga y lo vuelve a abrir.
param([string]$Rama = "main")

$ErrorActionPreference = "Continue"  # git escribe avisos en stderr: los errores se miran por el código de salida
try { [Console]::OutputEncoding = [System.Text.Encoding]::UTF8 } catch { }
$Raiz = $PSScriptRoot
$Python = Join-Path $Raiz ".venv\Scripts\python.exe"

function Paso([string]$t) { Write-Host "`n== $t" -ForegroundColor Cyan }
function Fallar([string]$t) { Write-Host "`nNO SE ACTUALIZÓ: $t" -ForegroundColor Red; exit 1 }
# safe.directory: por si la carpeta quedó a nombre de otro usuario de Windows.
function G { & git.exe -c "safe.directory=$($Raiz.Replace('\', '/'))" -C $Raiz @args }

if (-not (Get-Command git.exe -ErrorAction SilentlyContinue)) { Fallar "no está instalado git (git-scm.com)." }
if (-not (Test-Path (Join-Path $Raiz ".git"))) {
    Fallar "esta carpeta no es un clon del repositorio. Instalarla con: git clone https://github.com/FMilesi-Cloud/banco-remoto-cfw500.git"
}

Paso "Buscando la versión nueva"
Write-Host "Instalada: $(G log -1 --format='%h · %ad · %s' --date=format:'%d/%m/%Y %H:%M')"
$antes = G rev-parse HEAD
G fetch -q origin $Rama
if ($LASTEXITCODE -ne 0) { Fallar "no se pudo consultar GitHub (¿hay Internet? ¿sesión de GitHub iniciada en esta PC?)." }
if ($antes -eq (G rev-parse "origin/$Rama")) { Write-Host "`nYa está en la última versión." -ForegroundColor Green; exit 0 }
$tocados = G status --porcelain --untracked-files=no
if ($tocados) { Fallar "hay archivos del programa modificados en esta PC (no se pisan):`n$($tocados -join "`n")" }
G log --format="  %h  %ad  %s" --date=format:"%d/%m" "$antes..origin/$Rama" | Out-Host

Paso "Apagando el banco si está andando"
$andando = @(Get-NetTCPConnection -State Listen -LocalPort 8200 -ErrorAction SilentlyContinue)
foreach ($c in $andando) { Stop-Process -Id $c.OwningProcess -Force -ErrorAction SilentlyContinue }
Write-Host $(if ($andando) { "Apagado." } else { "No estaba andando." })

Paso "Bajando el código nuevo"
G merge -q --ff-only "origin/$Rama"
if ($LASTEXITCODE -ne 0) { Fallar "no se pudo aplicar la versión nueva (git merge)." }
if (Test-Path $Python) {
    & $Python -m pip install -q --disable-pip-version-check -r (Join-Path $Raiz "requirements.txt")
    if ($LASTEXITCODE -ne 0) { Fallar "falló la instalación de dependencias. Para volver atrás: git reset --hard $antes" }
}
# Opciones nuevas en .env.example que el .env de esta PC no tiene (se usa el valor por defecto).
$archEnv = Join-Path $Raiz ".env"
if (Test-Path $archEnv) {
    $tiene = (Get-Content $archEnv) -replace '=.*$', ''
    Get-Content (Join-Path $Raiz ".env.example") | Where-Object { $_ -match '^([A-Z_]+)=' -and $tiene -notcontains $Matches[1] } |
        ForEach-Object { Write-Host "  Opción nueva en .env.example: $_" -ForegroundColor Yellow }
}

if ($andando) { Start-Process (Join-Path $Raiz "INICIAR.cmd") -WorkingDirectory $Raiz; Write-Host "Se volvió a abrir INICIAR.cmd." }
Write-Host "`nACTUALIZADO: $(G log -1 --format='%h · %ad · %s' --date=format:'%d/%m/%Y %H:%M')" -ForegroundColor Green
exit 0
