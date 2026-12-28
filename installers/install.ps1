# MeshRelay installer engine. No admin rights. Old copies are moved to %USERPROFILE%\MeshRelay-backup, never deleted.
#   -Action Status|Install|Repair|Uninstall
#   -BlenderDir  extra Blender folder (the one that holds blender.exe)
#   -NoActivate  do not enable the add-on; -NoPath  do not touch the user PATH
param(
    [ValidateSet("Status", "Install", "Repair", "Uninstall")][string]$Action = "Install",
    [string]$BlenderDir = "", [switch]$NoActivate, [switch]$NoPath
)
$ErrorActionPreference = "Stop"
$root = Split-Path $PSScriptRoot -Parent
$dist = Join-Path $root "dist"
$pt = (Get-UICulture).Name -like "pt*"
function T($a, $b) { if ($pt) { $a } else { $b } }
$appDir = Join-Path $env:LOCALAPPDATA "MeshRelay"
$plugins = Join-Path $env:LOCALAPPDATA "Roblox\Plugins"
$plugin = Join-Path $plugins "MeshRelay.rbxmx"
$manifestPath = Join-Path $appDir "manifest.json"
$shortcut = Join-Path $env:APPDATA "Microsoft\Windows\Start Menu\Programs\MeshRelay Setup.lnk"
$script:backup = Join-Path $env:USERPROFILE ("MeshRelay-backup\" + (Get-Date -Format "yyyyMMdd-HHmmss"))

function Save-Old($path, $group) {
    if (-not (Test-Path -LiteralPath $path)) { return }
    $to = Join-Path $script:backup $group
    New-Item -ItemType Directory -Force $to | Out-Null
    $leaf = Split-Path $path -Leaf; $name = $leaf; $n = 1
    while (Test-Path -LiteralPath (Join-Path $to $name)) { $n++; $name = "$n-$leaf" }
    Move-Item -LiteralPath $path -Destination (Join-Path $to $name)
}
function Find-Blender {
    $dirs = @()
    foreach ($base in @($env:ProgramFiles, ${env:ProgramFiles(x86)})) {
        if ($base) { $dirs += Get-ChildItem (Join-Path $base "Blender Foundation") -Directory -ErrorAction SilentlyContinue | ForEach-Object FullName }
    }
    foreach ($key in "HKLM:\SOFTWARE\Microsoft\Windows\CurrentVersion\Uninstall\*", "HKCU:\SOFTWARE\Microsoft\Windows\CurrentVersion\Uninstall\*") {
        $dirs += Get-ItemProperty $key -ErrorAction SilentlyContinue | Where-Object { $_.DisplayName -eq "Blender" -and $_.InstallLocation } | ForEach-Object InstallLocation
    }
    $steam = (Get-ItemProperty "HKCU:\SOFTWARE\Valve\Steam" -ErrorAction SilentlyContinue).SteamPath
    if ($steam) {
        $libs = @($steam); $vdf = Join-Path $steam "steamapps\libraryfolders.vdf"
        if (Test-Path $vdf) { $libs += Select-String -Path $vdf -Pattern '"path"\s+"([^"]+)"' | ForEach-Object { $_.Matches[0].Groups[1].Value.Replace("\\", "\") } }
        $dirs += $libs | ForEach-Object { Join-Path $_ "steamapps\common\Blender" }
    }
    if ($BlenderDir) { $dirs += $BlenderDir }
    $seen = @{}
    foreach ($d in $dirs) {
        if (-not $d) { continue }
        $d = $d.TrimEnd("\"); $exe = Join-Path $d "blender.exe"
        if ($seen[$d.ToLower()] -or -not (Test-Path -LiteralPath $exe)) { continue }
        $seen[$d.ToLower()] = $true
        $ver = Get-ChildItem -LiteralPath $d -Directory | Where-Object Name -match '^\d+\.\d+$' | Select-Object -First 1
        if ($ver -and [version]$ver.Name -ge [version]"4.2") {
            [pscustomobject]@{ Version = $ver.Name; Exe = $exe; Python = (Join-Path $ver.FullName "python\bin\python.exe")
                Addons = (Join-Path $env:APPDATA "Blender Foundation\Blender\$($ver.Name)\scripts\addons") }
        }
    }
}
function Find-Studio {
    foreach ($base in @($env:LOCALAPPDATA, ${env:ProgramFiles(x86)}, $env:ProgramFiles)) {
        if ($base -and (Get-ChildItem (Join-Path $base "Roblox\Versions\*\RobloxStudioBeta.exe") -ErrorAction SilentlyContinue)) { return $true }
    }
    return $false
}
function Read-Version($addonDir) {
    $f = Join-Path $addonDir "servidor.py"
    if (-not (Test-Path -LiteralPath $f)) { return $null }
    $m = Select-String -LiteralPath $f -Pattern '^VERSAO = "([^"]+)"'
    if ($m) { $m.Matches[0].Groups[1].Value } else { "?" }
}
function Read-Manifest { if (Test-Path -LiteralPath $manifestPath) { Get-Content -LiteralPath $manifestPath -Raw -Encoding UTF8 | ConvertFrom-Json } }
function Test-Damaged($prefix) {
    $m = Read-Manifest
    if (-not $m) { return $false }
    foreach ($f in $m.files) {
        if ($f.path.StartsWith($prefix, [StringComparison]::OrdinalIgnoreCase)) {
            if (-not (Test-Path -LiteralPath $f.path) -or (Get-FileHash -LiteralPath $f.path).Hash -ne $f.hash) { return $true }
        }
    }
    return $false
}
function Get-Status {
    $package = if (Test-Path (Join-Path $dist "VERSION")) { (Get-Content (Join-Path $dist "VERSION") -Raw).Trim() } else { "?" }
    $blenders = @(Find-Blender | ForEach-Object {
        $dir = Join-Path $_.Addons "meshrelay"
        [pscustomobject]@{ Version = $_.Version; Installed = (Read-Version $dir); Damaged = (Test-Damaged $dir); Old = (Test-Path (Join-Path $_.Addons "blender_bridge")) }
    })
    $m = Read-Manifest
    [pscustomobject]@{ Package = $package; Blender = $blenders; Studio = (Find-Studio)
        Plugin = [bool](Test-Path -LiteralPath $plugin); PluginDamaged = (Test-Damaged $plugin)
        Cli = [bool](Test-Path -LiteralPath (Join-Path $appDir "meshrelay.cmd")); Installed = $(if ($m) { $m.version }) }
}
function Set-UserPath([bool]$add) {
    if ($NoPath) { return }
    $key = [Microsoft.Win32.Registry]::CurrentUser.OpenSubKey("Environment", $true)
    $value = [string]$key.GetValue("Path", "", "DoNotExpandEnvironmentNames")
    $kind = if ($value) { $key.GetValueKind("Path") } else { [Microsoft.Win32.RegistryValueKind]::ExpandString }
    $parts = @($value -split ";" | Where-Object { $_ -and $_.TrimEnd("\") -ne $appDir })
    if ($add) { $parts += $appDir }
    $new = $parts -join ";"
    if ($new -ne $value) {
        $key.SetValue("Path", $new, $kind)
        [Environment]::SetEnvironmentVariable("MeshRelayRefresh", $null, "User")   # tells new shells the environment changed
    }
    $key.Close()
}
function Set-Addon($blender, [bool]$enable) {
    if ($NoActivate) { return $true }
    if (Get-Process blender -ErrorAction SilentlyContinue) { return $false }
    $prefs = Join-Path $env:APPDATA "Blender Foundation\Blender\$($blender.Version)\config\userpref.blend"
    if (Test-Path -LiteralPath $prefs) {
        $to = Join-Path $script:backup "prefs-$($blender.Version)"
        New-Item -ItemType Directory -Force $to | Out-Null
        Copy-Item -LiteralPath $prefs $to
    }
    $op = if ($enable) { "enable" } else { "disable" }
    # enable() não lança erro quando falha, só devolve None: conferir antes de dizer que ativou
    $check = if ($enable) { "assert m; " } else { "" }
    $code = "import bpy,addon_utils; m=addon_utils.$op('meshrelay', default_set=True); ${check}bpy.ops.wm.save_userpref()"
    $p = Start-Process -FilePath $blender.Exe -ArgumentList "-b", "--python-exit-code", "3", "--python-expr", "`"$code`"" -WindowStyle Hidden -PassThru -Wait
    return $p.ExitCode -eq 0
}

if ($Action -eq "Status") { Get-Status; return }
$blenders = @(Find-Blender)
if ($Action -eq "Uninstall") {
    "STEP 20 " + (T "Removendo o complemento do Blender" "Removing the Blender add-on")
    foreach ($b in $blenders) {
        $dir = Join-Path $b.Addons "meshrelay"
        if (Test-Path -LiteralPath $dir) {
            if (-not (Set-Addon $b $false)) { "WARN " + (T "Feche o Blender para desativar o complemento nas preferências." "Close Blender to disable the add-on in preferences.") }
            Save-Old $dir "blender-$($b.Version)"
        }
    }
    "STEP 55 " + (T "Removendo o plugin do Studio" "Removing the Studio plugin")
    Save-Old $plugin "studio"
    "STEP 75 " + (T "Removendo a linha de comando" "Removing the command line")
    Set-UserPath $false
    Save-Old $appDir "app"
    Save-Old $shortcut "shortcut"
    "STEP 100 " + (T "Desinstalado. Seus arquivos .blend, lugares e configurações ficaram como estavam." "Uninstalled. Your .blend files, places and settings were left as they were.")
    "OK backup: $script:backup"
    return
}

$zip = Join-Path $dist "meshrelay.zip"; $pluginSrc = Join-Path $dist "MeshRelay.rbxmx"; $cli = Join-Path $root "automation\meshrelay.py"
foreach ($f in $zip, $pluginSrc, (Join-Path $dist "VERSION"), $cli) {
    if (-not (Test-Path -LiteralPath $f)) { throw (T "Pacote incompleto, falta: $f" "Incomplete package, missing: $f") }
}
$version = (Get-Content (Join-Path $dist "VERSION") -Raw).Trim()
$files = @()
if (-not $blenders) { "WARN " + (T "Blender 4.2 ou mais novo não foi encontrado. Instale o Blender ou aponte a pasta." "Blender 4.2 or newer was not found. Install it or point to its folder.") }
foreach ($b in $blenders) {
    "STEP 20 " + (T "Instalando no Blender $($b.Version)" "Installing into Blender $($b.Version)")
    New-Item -ItemType Directory -Force $b.Addons | Out-Null
    Save-Old (Join-Path $b.Addons "blender_bridge") "blender-$($b.Version)"
    Save-Old (Join-Path $b.Addons "meshrelay") "blender-$($b.Version)"
    Expand-Archive -LiteralPath $zip -DestinationPath $b.Addons
    $files += Get-ChildItem -LiteralPath (Join-Path $b.Addons "meshrelay") -File | ForEach-Object FullName
    if (-not (Set-Addon $b $true)) {
        "WARN " + (T "Blender $($b.Version): feche o Blender e clique em Reparar para ativar (ou ative 'MeshRelay' em Preferências > Complementos)." "Blender $($b.Version): close Blender and click Repair to enable it (or enable 'MeshRelay' in Preferences > Add-ons).")
    }
}
"STEP 55 " + (T "Instalando o plugin do Roblox Studio" "Installing the Roblox Studio plugin")
if (Find-Studio) {
    New-Item -ItemType Directory -Force $plugins | Out-Null
    Save-Old (Join-Path $plugins "BlenderBridge.rbxmx") "studio"
    Save-Old $plugin "studio"
    Copy-Item -LiteralPath $pluginSrc -Destination $plugin
    $files += $plugin
} else { "WARN " + (T "Roblox Studio não encontrado: instale o Studio e clique em Reparar." "Roblox Studio not found: install it and click Repair.") }

"STEP 75 " + (T "Instalando a linha de comando" "Installing the command line")
New-Item -ItemType Directory -Force $appDir | Out-Null
Copy-Item -LiteralPath $cli -Destination $appDir -Force
$python = ($blenders | Where-Object { Test-Path -LiteralPath $_.Python } | Select-Object -First 1).Python
if (-not $python) { $python = "python" }
[IO.File]::WriteAllText((Join-Path $appDir "meshrelay.cmd"), "@echo off`r`nchcp 65001 >nul`r`n`"$python`" `"%~dp0meshrelay.py`" %*`r`n", (New-Object Text.UTF8Encoding($false)))
$files += (Join-Path $appDir "meshrelay.cmd"), (Join-Path $appDir "meshrelay.py")
Set-UserPath $true
# keep a copy of the installer so repair and uninstall work after the download is gone
$setup = Join-Path $appDir "setup"
if ($root.TrimEnd("\") -ne $setup) {
    foreach ($sub in "dist", "installers", "automation") { New-Item -ItemType Directory -Force (Join-Path $setup $sub) | Out-Null }
    Copy-Item -LiteralPath $zip, $pluginSrc, (Join-Path $dist "VERSION") -Destination (Join-Path $setup "dist") -Force
    Copy-Item -Path (Join-Path $PSScriptRoot "*.ps1") -Destination (Join-Path $setup "installers") -Force
    Copy-Item -LiteralPath $cli -Destination (Join-Path $setup "automation") -Force
}
New-Item -ItemType Directory -Force (Split-Path $shortcut) | Out-Null
$link = (New-Object -ComObject WScript.Shell).CreateShortcut($shortcut)
$link.TargetPath = "powershell.exe"
$link.Arguments = "-NoProfile -ExecutionPolicy Bypass -WindowStyle Hidden -File `"$setup\installers\gui.ps1`""
$link.Save()

"STEP 90 " + (T "Registrando a instalação" "Recording the installation")
$manifest = @{ version = $version; files = @($files | ForEach-Object { @{ path = $_; hash = (Get-FileHash -LiteralPath $_).Hash } }) }
[IO.File]::WriteAllText($manifestPath, ($manifest | ConvertTo-Json -Depth 4), (New-Object Text.UTF8Encoding($false)))
"STEP 100 " + (T "Pronto. Reinicie o Roblox Studio se ele estiver aberto." "Done. Restart Roblox Studio if it is open.")
"OK $version"
