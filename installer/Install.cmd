@echo off
setlocal EnableExtensions DisableDelayedExpansion
cd /d "%~dp0" || exit /b 1
if not defined LOCALAPPDATA goto :failure
if not defined BIODESK_INSTALL_ROOT set "BIODESK_INSTALL_ROOT=%LOCALAPPDATA%\BioDesk"
set "ROOT=%BIODESK_INSTALL_ROOT%\@DIRECTORY@"
if not exist "%ROOT%" (
    mkdir "%ROOT%" || goto :failure
)
echo BioDesk @VERSION@ - Windows x64
echo 1/5  Checking the local files...
"%SystemRoot%\System32\WindowsPowerShell\v1.0\powershell.exe" -NoProfile -NonInteractive -Command "$ErrorActionPreference='Stop'; foreach($item in @{'SHA256SUMS'='@SUMS@';'scripts/setup.py'='@SETUP@';'assets/runtime.tar.gz'='@RUNTIME@'}.GetEnumerator()) { if ((Get-FileHash -LiteralPath $item.Key -Algorithm SHA256).Hash -ne $item.Value) { throw ('SHA-256 mismatch: '+$item.Key) } }" || goto :failure
if "%BIODESK_REPAIR%"=="1" goto :unpack
if exist "%ROOT%\.runtime-@RUNTIME@" if exist "%ROOT%\runtime\python.exe" goto :ready
:unpack
echo 2/5  Unpacking the bundled Python and local tools...
if not exist "%SystemRoot%\System32\tar.exe" (
    echo Windows 10 version 1803 or later with tar.exe is required.
    goto :failure
)
"%SystemRoot%\System32\tar.exe" -xzf "assets\runtime.tar.gz" -C "%ROOT%" || goto :failure
type nul > "%ROOT%\.runtime-@RUNTIME@"
:ready
set "PYTHONHOME="
set "PYTHONPATH="
set "PYTHONUTF8=1"
"%ROOT%\runtime\python.exe" -I -B -u "scripts\setup.py" --root "%ROOT%" %*
if errorlevel 1 goto :failure
exit /b 0
:failure
echo Installation did not finish. Review the message above.
if "%~1"=="" pause
exit /b 1
