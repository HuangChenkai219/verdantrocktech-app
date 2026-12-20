param([ValidateSet('build','dev','run','test','rust-test')][string]$Action = 'run')
$ErrorActionPreference = 'Stop'
$desktopRoot = Split-Path $PSScriptRoot -Parent
$repoRoot = Split-Path $desktopRoot -Parent
$toolsRoot = Join-Path $repoRoot '.desktop-tools'
Set-Location -LiteralPath $desktopRoot
if (Test-Path "$toolsRoot\cargo\bin\cargo.exe") {
    $env:CARGO_HOME = "$toolsRoot\cargo"
    $env:RUSTUP_HOME = "$toolsRoot\rustup"
    $env:PATH = "$toolsRoot\cargo\bin;$env:PATH"
}
if (Test-Path "$toolsRoot\msvc\VC\Tools\MSVC") {
    $vcDir = Get-ChildItem "$toolsRoot\msvc\VC\Tools\MSVC" -Directory | Sort-Object Name -Descending | Select-Object -First 1
    $sdkRoot = "$toolsRoot\msvc\Windows Kits\10"
    $sdkDir = Get-ChildItem "$sdkRoot\Lib" -Directory | Sort-Object Name -Descending | Select-Object -First 1
    $env:PATH = "$($vcDir.FullName)\bin\Hostx64\x64;$sdkRoot\bin\$($sdkDir.Name)\x64;$env:PATH"
    $env:INCLUDE = "$($vcDir.FullName)\include;$sdkRoot\Include\$($sdkDir.Name)\ucrt;$sdkRoot\Include\$($sdkDir.Name)\shared;$sdkRoot\Include\$($sdkDir.Name)\um;$sdkRoot\Include\$($sdkDir.Name)\winrt"
    $env:LIB = "$($vcDir.FullName)\lib\x64;$sdkRoot\Lib\$($sdkDir.Name)\ucrt\x64;$sdkRoot\Lib\$($sdkDir.Name)\um\x64"
}
switch ($Action) {
    'build' {
        npm.cmd run tauri -- build --debug --no-bundle
        if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }
        # Never select a build automatically. Collect only older, unpinned packages.
        $python = Join-Path $repoRoot '.venv/Scripts/python.exe'
        if (Test-Path -LiteralPath $python -PathType Leaf) {
            & $python -I -B (Join-Path $PSScriptRoot 'retain_windows_builds.py') --apply
            if ($LASTEXITCODE -ne 0) { Write-Warning 'Retention skipped. Verify the current and previous package manifests.' }
        }
        exit 0
    }
    'dev' { npm.cmd run desktop:dev; exit $LASTEXITCODE }
    'test' { npm.cmd test; exit $LASTEXITCODE }
    'rust-test' { cargo test --manifest-path src-tauri/Cargo.toml --features custom-protocol; exit $LASTEXITCODE }
    'run' {
        $exe = Join-Path $desktopRoot 'src-tauri\target\debug\verdantrock-desktop.exe'
        if (!(Test-Path -LiteralPath $exe)) { throw 'D1_BUILD_MISSING: run .\scripts\windows.ps1 build first.' }
        Start-Process -FilePath $exe -WorkingDirectory $desktopRoot -WindowStyle Normal
    }
}
