@echo off
setlocal
set "NOELS_QZ_SOURCE=%~dp0noels-root.crt"
powershell.exe -NoProfile -Command "$ErrorActionPreference='Stop'; try { $src=$env:NOELS_QZ_SOURCE; if ((Get-FileHash -Algorithm SHA256 -LiteralPath $src).Hash -ne 'ROOT_FILE_HASH') {throw 'Extract the complete, original ZIP and try again.'}; $app=Join-Path $env:ProgramFiles 'QZ Tray'; if (!(Test-Path (Join-Path $app 'qz-tray.exe'))) {throw 'QZ Tray was not found in Program Files.'}; $dst=Join-Path $app 'override.crt'; if (Test-Path $dst) {if ((Get-FileHash -LiteralPath $dst).Hash -ne (Get-FileHash -LiteralPath $src).Hash) {throw 'Another QZ trust certificate is installed. Ask Spxcorp to review it before replacing it.'}} else {[IO.File]::Copy($src,$dst,$false)}; Write-Output 'Noels certificate installed for QZ Tray. Restart QZ Tray, then refresh Noels POS.' } catch {Write-Host $_.Exception.Message; exit 1}"
set "NOELS_QZ_RESULT=%errorlevel%"
pause
exit /b %NOELS_QZ_RESULT%
