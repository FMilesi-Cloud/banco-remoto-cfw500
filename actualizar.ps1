# Deja esta carpeta en la última release (versión publicada en GitHub, tag v1.2.3). Doble clic en ACTUALIZAR.cmd.
# En main se desarrolla; la PC del banco instala solo releases (ver docs/INSTALACION.md, "Actualizar").
# ACTUALIZAR.cmd v1.0.0 = esa versión;  ACTUALIZAR.cmd main = lo último de main, para probar.
# No toca la configuración (.env) ni las grabaciones. Si el banco estaba andando, lo apaga y lo vuelve a abrir.
# Si la PC no tiene Git lo instala (winget), y si la carpeta vino en un ZIP la convierte en un clon del repositorio.
param([string]$Version = "")

$ErrorActionPreference = "Continue"  # git escribe avisos en stderr: los errores se miran por el código de salida
try { [Console]::OutputEncoding = [System.Text.Encoding]::UTF8 } catch { }
$Raiz = $PSScriptRoot
$Python = Join-Path $Raiz ".venv\Scripts\python.exe"
$Repo = "https://github.com/FMilesi-Cloud/banco-remoto-cfw500.git"  # las PCs que quedaron apuntando a LaboratorioRemotoBanco vuelven solas acá

function Paso([string]$t) { Write-Host "`n== $t" -ForegroundColor Cyan }
function Fallar([string]$t) { Write-Host "`nNO SE ACTUALIZÓ: $t" -ForegroundColor Red; exit 1 }
# safe.directory: por si la carpeta quedó a nombre de otro usuario de Windows.
function G { & git.exe -c "safe.directory=$($Raiz.Replace('\', '/'))" -C $Raiz @args }

function Instalar-Git {
    Paso "Instalando Git (no está en esta PC)"
    if (-not (Get-Command winget.exe -ErrorAction SilentlyContinue)) {
        Fallar "falta Git y esta PC no tiene winget para instalarlo solo. Instalarlo desde https://git-scm.com/download/win y volver a abrir ACTUALIZAR.cmd."
    }
    Write-Host "Puede aparecer una ventana de Windows pidiendo permiso de administrador: aceptarla."
    winget install --id Git.Git -e --source winget --silent --accept-source-agreements --accept-package-agreements | Out-Host
    # Esta ventana no ve el PATH que dejó el instalador: se vuelve a leer y, por las dudas, se suma la carpeta de Git.
    $env:Path = [Environment]::GetEnvironmentVariable("Path", "Machine") + ";" + [Environment]::GetEnvironmentVariable("Path", "User") +
        ";$env:ProgramFiles\Git\cmd"
    if (-not (Get-Command git.exe -ErrorAction SilentlyContinue)) {
        Fallar "no se pudo instalar Git. Instalarlo desde https://git-scm.com/download/win y volver a abrir ACTUALIZAR.cmd."
    }
    Write-Host "Git instalado: $(git.exe --version)" -ForegroundColor Green
}

if (-not (Get-Command git.exe -ErrorAction SilentlyContinue)) { Instalar-Git }
$primeraVez = -not (Test-Path (Join-Path $Raiz ".git"))

Paso "Buscando la versión nueva"
if ($primeraVez) {
    # La carpeta vino copiada o en un ZIP: se la conecta al repositorio sin borrar nada (.env y grabaciones quedan).
    Write-Host "Esta carpeta todavía no está conectada al repositorio: se conecta ahora (solo la primera vez)."
    G init -q
    G remote add origin $Repo
} else {
    Write-Host "Instalada: $(G describe --tags --always) · $(G log -1 --format='%ad · %s' --date=format:'%d/%m/%Y')"
}
G remote set-url origin $Repo  # las PCs instaladas desde el repositorio viejo pasan solas al nuevo
G fetch -q --tags --force origin main
if ($LASTEXITCODE -ne 0) {
    if ($primeraVez) { Remove-Item -Recurse -Force (Join-Path $Raiz ".git") }  # para reintentar desde cero
    Fallar "no se pudo consultar GitHub (¿hay Internet?)."
}
if (-not $Version) {
    # La última release publicada (no un tag suelto ni un borrador). Sin acceso a la API, el tag más nuevo.
    try { $Version = (Invoke-RestMethod "https://api.github.com/repos/FMilesi-Cloud/banco-remoto-cfw500/releases/latest" -UseBasicParsing -TimeoutSec 15).tag_name }
    catch { $Version = @(G tag -l "v*" --sort=-v:refname)[0] }
}
if (-not $Version) { Write-Host "Todavía no hay ninguna release: se usa lo último de main."; $Version = "main" }
$Destino = if ($Version -eq "main") { "origin/main" } else { "refs/tags/$Version" }
if (-not (G rev-parse -q --verify "$Destino^{commit}")) { Fallar "no existe la versión '$Version' en GitHub." }
Write-Host "Versión a instalar: $Version"
if ($primeraVez) {
    # Los archivos del programa que difieren de GitHub se guardan en una carpeta de respaldo antes de reemplazarlos.
    G reset -q $Destino
    $distintos = @(G diff --name-only)
    if ($distintos) {
        $respaldo = Join-Path $Raiz ("respaldo-" + (Get-Date -Format "yyyyMMdd-HHmm"))
        foreach ($f in $distintos) {
            $destino = Join-Path $respaldo $f
            New-Item -ItemType Directory -Force (Split-Path $destino) | Out-Null
            Copy-Item (Join-Path $Raiz $f) $destino
        }
        Write-Host "Copia de los $($distintos.Count) archivos que se reemplazan en $respaldo"
    }
} else {
    $antes = G rev-parse HEAD
    if ($antes -eq (G rev-parse "$Destino^{commit}")) { Write-Host "`nYa está en $Version." -ForegroundColor Green; exit 0 }
    $tocados = G status --porcelain --untracked-files=no
    if ($tocados) { Fallar "hay archivos del programa modificados en esta PC (no se pisan):`n$($tocados -join "`n")" }
    G log --format="  %h  %ad  %s" --date=format:"%d/%m" "$antes..$Destino" | Out-Host
}

Paso "Apagando el banco si está andando"
$andando = @(Get-NetTCPConnection -State Listen -LocalPort 8200 -ErrorAction SilentlyContinue)
foreach ($c in $andando) { Stop-Process -Id $c.OwningProcess -Force -ErrorAction SilentlyContinue }
Write-Host $(if ($andando) { "Apagado." } else { "No estaba andando." })

Paso "Bajando el código nuevo"
# Queda exactamente esa versión (los cambios locales ya se frenaron arriba). "detached HEAD" es lo esperado.
if ($primeraVez) { G checkout -q -- . }
G -c advice.detachedHead=false checkout -q --detach $Destino
if ($LASTEXITCODE -ne 0) { Fallar "no se pudo aplicar la versión nueva (git)." }
if (Test-Path $Python) {
    & $Python -m pip install -q --disable-pip-version-check -r (Join-Path $Raiz "requirements.txt")
    if ($LASTEXITCODE -ne 0) {
        Fallar "falló la instalación de dependencias.$(if (-not $primeraVez) { " Para volver atrás: git reset --hard $antes" })"
    }
}
# Opciones nuevas en .env.example que el .env de esta PC no tiene (se usa el valor por defecto).
$archEnv = Join-Path $Raiz ".env"
if (Test-Path $archEnv) {
    $tiene = (Get-Content $archEnv) -replace '=.*$', ''
    Get-Content (Join-Path $Raiz ".env.example") | Where-Object { $_ -match '^([A-Z_]+)=' -and $tiene -notcontains $Matches[1] } |
        ForEach-Object { Write-Host "  Opción nueva en .env.example: $_" -ForegroundColor Yellow }
}

if ($andando) { Start-Process (Join-Path $Raiz "INICIAR.cmd") -WorkingDirectory $Raiz; Write-Host "Se volvió a abrir INICIAR.cmd." }
Write-Host "`nACTUALIZADO a ${Version}: $(G log -1 --format='%h · %ad · %s' --date=format:'%d/%m/%Y %H:%M')" -ForegroundColor Green
exit 0
