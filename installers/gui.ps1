# MeshRelay Setup window. All work is done by install.ps1.
#   -Screenshot <png> : render the window to an image and exit (used for docs)
param([string]$Screenshot = "")
$ErrorActionPreference = "Stop"
Add-Type -AssemblyName System.Windows.Forms, System.Drawing
[Windows.Forms.Application]::EnableVisualStyles()
$engine = Join-Path $PSScriptRoot "install.ps1"
$pt = (Get-UICulture).Name -like "pt*"
function T($a, $b) { if ($pt) { $a } else { $b } }
$script:blenderDir = ""

function Color($r, $g, $b) { [Drawing.Color]::FromArgb($r, $g, $b) }
$bg = Color 30 31 34; $card = Color 41 43 48; $fg = Color 232 234 238; $dim = Color 154 160 171
$orange = Color 234 118 0; $green = Color 62 180 108; $red = Color 214 80 68; $amber = Color 230 174 52; $field = Color 52 54 60

$form = New-Object Windows.Forms.Form
$form.Text = "MeshRelay Setup"; $form.ClientSize = New-Object Drawing.Size(540, 520); $form.BackColor = $bg; $form.ForeColor = $fg
$form.FormBorderStyle = "FixedSingle"; $form.MaximizeBox = $false; $form.StartPosition = "CenterScreen"; $form.Font = New-Object Drawing.Font("Segoe UI", 10)

function Label($text, $x, $y, $w, $h, $color, $size = 10, $style = "Regular") {
    $l = New-Object Windows.Forms.Label
    $l.Text = $text; $l.SetBounds($x, $y, $w, $h); $l.ForeColor = $color; $l.BackColor = [Drawing.Color]::Transparent
    $l.Font = New-Object Drawing.Font("Segoe UI", $size, [Drawing.FontStyle]$style)
    $form.Controls.Add($l); $l
}
function Button($text, $x, $y, $w, $h, $back, $action) {
    $b = New-Object Windows.Forms.Button
    $b.Text = $text; $b.SetBounds($x, $y, $w, $h); $b.BackColor = $back; $b.ForeColor = $fg; $b.FlatStyle = "Flat"; $b.FlatAppearance.BorderSize = 0
    $b.Add_Click($action); $form.Controls.Add($b); $b
}

$bar = New-Object Windows.Forms.Panel; $bar.SetBounds(20, 20, 5, 46); $bar.BackColor = $orange; $form.Controls.Add($bar)
[void](Label "MeshRelay" 34 14 300 34 $fg 18 "Bold")
[void](Label "Connect. Create. Sync." 36 48 300 22 $dim)
$versions = Label "" 300 24 220 44 $dim 9
$versions.TextAlign = "TopRight"

$rows = @{}
$y = 92
foreach ($item in @(@("blender", "Blender"), @("studio", "Roblox Studio"), @("cli", (T "Linha de comando" "Command line")))) {
    $p = New-Object Windows.Forms.Panel; $p.SetBounds(20, $y, 500, 58); $p.BackColor = $card; $form.Controls.Add($p)
    $name = Label $item[1] 0 0 10 10 $fg 11 "Bold"; $p.Controls.Add($name); $name.SetBounds(14, 8, 200, 22)
    $detail = Label "" 0 0 10 10 $dim 9; $p.Controls.Add($detail); $detail.SetBounds(14, 32, 470, 20)
    $state = Label "" 0 0 10 10 $dim 10 "Bold"; $p.Controls.Add($state); $state.SetBounds(284, 8, 202, 22); $state.TextAlign = "TopRight"
    $rows[$item[0]] = @($state, $detail); $y += 66
}

$progress = New-Object Windows.Forms.ProgressBar; $progress.SetBounds(20, 298, 500, 8); $form.Controls.Add($progress)
$log = New-Object Windows.Forms.TextBox
$log.Multiline = $true; $log.ReadOnly = $true; $log.ScrollBars = "Vertical"; $log.BorderStyle = "None"; $log.BackColor = $card; $log.ForeColor = $fg
$log.Font = New-Object Drawing.Font("Segoe UI", 9); $log.SetBounds(20, 316, 500, 100); $form.Controls.Add($log)

function Say($text) { $log.AppendText($text + "`r`n"); [Windows.Forms.Application]::DoEvents() }
function Set-Row($key, $text, $color, $detail) { $rows[$key][0].Text = $text; $rows[$key][0].ForeColor = $color; $rows[$key][1].Text = $detail }

function Refresh-Status {
    $s = & $engine -Action Status -BlenderDir $script:blenderDir
    $installed = if ($s.Installed) { $s.Installed } else { T "nenhuma" "none" }
    $versions.Text = (T "Neste pacote: " "In this package: ") + $s.Package + "`r`n" + (T "Instalada: " "Installed: ") + $installed
    $list = @($s.Blender)
    if (-not $list) { Set-Row "blender" (T "Ausente" "Missing") $red (T "Blender 4.2 ou mais novo não encontrado." "Blender 4.2 or newer not found.") }
    else {
        $detail = ($list | ForEach-Object { "Blender $($_.Version): " + $(if ($_.Installed) { "MeshRelay $($_.Installed)" } elseif ($_.Old) { "Blender Bridge" } else { T "sem MeshRelay" "no MeshRelay" }) }) -join " · "
        if (@($list | Where-Object Damaged)) { Set-Row "blender" (T "Precisa de reparo" "Needs repair") $amber $detail }
        elseif (@($list | Where-Object Installed)) { Set-Row "blender" (T "Instalado" "Installed") $green $detail }
        else { Set-Row "blender" (T "Encontrado" "Found") $orange $detail }
    }
    if ($s.PluginDamaged) { Set-Row "studio" (T "Precisa de reparo" "Needs repair") $amber (T "O plugin foi alterado ou removido." "The plugin was changed or removed.") }
    elseif ($s.Plugin) { Set-Row "studio" (T "Instalado" "Installed") $green (T "Plugin na pasta de plugins do Studio." "Plugin is in the Studio plugins folder.") }
    elseif ($s.Studio) { Set-Row "studio" (T "Encontrado" "Found") $orange (T "Plugin ainda não instalado." "Plugin not installed yet.") }
    else { Set-Row "studio" (T "Ausente" "Missing") $red (T "Roblox Studio não encontrado." "Roblox Studio not found.") }
    if ($s.Cli) { Set-Row "cli" (T "Instalada" "Installed") $green (T "Comando: meshrelay (em um terminal novo)." "Command: meshrelay (in a new terminal).") }
    else { Set-Row "cli" (T "Ausente" "Missing") $dim (T "Para agentes de IA e scripts." "For AI agents and scripts.") }
    $install.Text = if ($s.Installed) { T "Atualizar" "Update" } else { T "Instalar" "Install" }
}

function Run($action) {
    $buttons | ForEach-Object { $_.Enabled = $false }
    $log.Clear(); $progress.Value = 0
    try {
        & $engine -Action $action -BlenderDir $script:blenderDir | ForEach-Object {
            if ($_ -match '^STEP ([\d\.,]+) (.*)$') { $progress.Value = [Math]::Min(100, [int][double]($Matches[1] -replace ",", ".")); Say $Matches[2] }
            elseif ($_ -match '^WARN (.*)$') { Say ((T "Atenção: " "Note: ") + $Matches[1]) }
            elseif ($_ -match '^OK (.*)$') { Say ((T "Concluído. " "Finished. ") + $Matches[1]) }
        }
    } catch { Say ((T "Erro: " "Error: ") + $_.Exception.Message) }
    Refresh-Status
    $buttons | ForEach-Object { $_.Enabled = $true }
}

$install = Button (T "Instalar" "Install") 20 430 240 42 $orange { Run "Install" }
$install.Font = New-Object Drawing.Font("Segoe UI", 11, [Drawing.FontStyle]::Bold)
$repair = Button (T "Reparar" "Repair") 270 430 120 42 $field { Run "Repair" }
$remove = Button (T "Desinstalar" "Uninstall") 400 430 120 42 $field {
    $q = T "Desinstalar o MeshRelay? Seus projetos e modelos não são tocados." "Uninstall MeshRelay? Your projects and models are not touched."
    if ([Windows.Forms.MessageBox]::Show($q, "MeshRelay", "YesNo", "Question") -eq "Yes") { Run "Uninstall" }
}
$pick = Button (T "Escolher pasta do Blender…" "Choose Blender folder…") 20 480 240 28 $bg {
    $d = New-Object Windows.Forms.FolderBrowserDialog
    $d.Description = T "Pasta onde está o blender.exe" "Folder that holds blender.exe"
    if ($d.ShowDialog() -eq "OK") { $script:blenderDir = $d.SelectedPath; Refresh-Status }
}
$pick.ForeColor = $dim; $pick.TextAlign = "MiddleLeft"
$buttons = @($install, $repair, $remove, $pick)

Refresh-Status
Say (T "Clique em Instalar. Não precisa de administrador." "Click Install. No administrator rights needed.")

if ($Screenshot) {
    $form.StartPosition = "Manual"; $form.Location = New-Object Drawing.Point(-3000, -3000); $form.ShowInTaskbar = $false
    $form.Show(); [Windows.Forms.Application]::DoEvents()
    $bmp = New-Object Drawing.Bitmap($form.Width, $form.Height)
    $form.DrawToBitmap($bmp, (New-Object Drawing.Rectangle(0, 0, $form.Width, $form.Height)))
    $bmp.Save($Screenshot); $form.Close(); return
}
[void]$form.ShowDialog()
