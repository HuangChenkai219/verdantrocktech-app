param([ValidateSet('researcher','admin','readonly','sales','admin2')][string]$Role='researcher', [string]$StopDirectory='', [switch]$ReviewWrites, [switch]$ExportWrites, [switch]$ConfigurationWrites, [switch]$ControlWrites, [switch]$Experience, [switch]$Crm, [switch]$Materials)
$ErrorActionPreference='Stop'
$repoRoot=Split-Path (Split-Path $PSScriptRoot -Parent) -Parent
$python=Join-Path $repoRoot '.venv\Scripts\python.exe'
$script=Join-Path $repoRoot 'scripts\d1_3_desktop.py'
if($Crm){$ExportWrites=$true}
if($Materials){$ExportWrites=$true}
if($Experience){$ControlWrites=$true}
if($ControlWrites){$ConfigurationWrites=$true}
if($ConfigurationWrites){$ExportWrites=$true}
if($ExportWrites){$ReviewWrites=$true}
$developmentStage=if($Materials){'D3'}elseif($Crm){'D2'}elseif($Experience){'D1.5'}elseif($ControlWrites){'D1.4-C'}elseif($ConfigurationWrites){'D1.4-C1'}elseif($ExportWrites){'D1.4-B'}elseif($ReviewWrites){'D1.4-A'}else{'D1.3'}
if ($StopDirectory) {
    & $python -B $script stop --directory $StopDirectory
    exit $LASTEXITCODE
}
# Use the verified desktop binary while keeping the D1.3 fixture and permissions isolated.
$exe = & $python -I -B -X utf8 -c "import sys;sys.path.insert(0,sys.argv[1]);import windows_dev as dev;print(dev.artifact_path(dev.check_artifact()))" (Join-Path $repoRoot 'scripts')
if ($LASTEXITCODE -ne 0 -or !(Test-Path -LiteralPath $exe -PathType Leaf)) { throw 'Verified desktop build required.' }
Push-Location -LiteralPath $repoRoot
try {
    $prepareArgs=@('-B',$script,'prepare');if($ReviewWrites){$prepareArgs+='--review-writes'}
    if($ExportWrites){$prepareArgs+='--export-writes'}
    if($ConfigurationWrites){$prepareArgs+='--configuration-writes'}
    if($ControlWrites){$prepareArgs+='--control-writes'}
    if($Crm){$prepareArgs+='--crm-writes'}
    if($Materials){$prepareArgs+='--material-writes'}
    if($Role -eq 'admin2' -and !$ControlWrites){throw 'Second admin fixture requires -ControlWrites'}
    $prepared=(& $python @prepareArgs | ConvertFrom-Json)
    if ($LASTEXITCODE -ne 0 -or !$prepared.directory) { throw 'Isolated preparation failed' }
    $directory=$prepared.directory
    $supervisor=Start-Process -FilePath $python -ArgumentList @('-B',('"'+$script+'"'),'serve','--directory',('"'+$directory+'"')) -WorkingDirectory $repoRoot -WindowStyle Hidden -PassThru
    $settings=Get-Content (Join-Path $directory 'settings.json') -Raw | ConvertFrom-Json
    $ready=$false
    for($attempt=0;$attempt -lt 80;$attempt++) {
        if($supervisor.HasExited){throw 'Owned supervisor stopped; inspect the isolated api.log/worker.log.'}
        try {$health=Invoke-RestMethod -Uri ("http://127.0.0.1:"+$settings.port+'/v1/health') -TimeoutSec 1; if($health.data.mode -eq 'development' -and !$health.data.real_network_enabled){$ready=$true;break}} catch {}
        Start-Sleep -Milliseconds 200
    }
    if(!$ready){& $python -B $script stop --directory $directory;throw 'Isolated API readiness timed out'}
    $configDirectory=if($Role -eq 'researcher'){$directory}else{$directory+'_'+$Role}
    $oldConfig=$env:VERDANTROCK_D13_CONFIG
    try {
        $env:VERDANTROCK_D13_CONFIG=Join-Path $configDirectory 'desktop-connection.json'
        Start-Process -FilePath $exe -WorkingDirectory (Split-Path $exe -Parent) -WindowStyle Normal
    } finally { $env:VERDANTROCK_D13_CONFIG=$oldConfig }
    Write-Output "$developmentStage isolated API/Worker directory: $directory"
    Write-Output 'Desktop close does not stop shared services. Stop only this owned environment with:'
    Write-Output ('.\desktop\scripts\launch-d13.ps1 -StopDirectory "'+$directory+'"')
} finally {Pop-Location}
