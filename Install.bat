@echo off
setlocal EnableExtensions DisableDelayedExpansion
title Claude Codex Bridge
echo Claude Codex Bridge
echo Installing the skill for Claude Code and Codex...
echo.

rem All files come from this download. Only these three files are installed.
set "files=NOTICES.md agents\openai.yaml SKILL.md"
set "source=%~dp0skills\claude-codex-bridge"
for %%F in (%files%) do (
    if not exist "%source%\%%F" goto incomplete
    if exist "%source%\%%F\" goto incomplete
    for %%I in ("%source%\%%F") do if %%~zI EQU 0 goto incomplete
)

set "dest="
set "backup="
if not defined USERPROFILE goto failed
if not exist "%USERPROFILE%\" goto failed
set "claude=%USERPROFILE%\.claude"
set "codex=%USERPROFILE%\.agents"
set "old=%USERPROFILE%\.codex"
if defined CLAUDE_CONFIG_DIR set "claude=%CLAUDE_CONFIG_DIR%"
if defined CODEX_HOME set "old=%CODEX_HOME%"
if exist "%old%\skills\claude-codex-bridge\" (
    if exist "%codex%\skills\claude-codex-bridge\" goto duplicate
    set "codex=%old%"
)

rem Check both destinations and save changed files before updating either app.
set "data=%USERPROFILE%\.claude-codex-bridge"
set "backup=%data%\backups\install-%RANDOM%-%RANDOM%"
if exist "%backup%" goto failed
for %%I in ("%data%" "%data%\backups") do (
    set "attr=%%~aI"
    call :ordinary || goto blocked
)
for %%P in (check install) do (
    set "phase=%%P"
    set "app=Claude"
    set "root=%claude%"
    call :skill || goto failed
    set "app=Codex"
    set "root=%codex%"
    call :skill || goto failed
)

echo.
echo Ready! Start a new chat in Claude Code or Codex.
echo Select Claude Codex Bridge when you want to pick up a project.
if exist "%backup%\" echo Previous files saved in "%backup%"
echo.
pause
exit /b 0

:skill
set "dest=%root%\skills\claude-codex-bridge"
for %%I in ("%root%" "%root%\skills" "%dest%" "%dest%\agents") do (
    set "attr=%%~aI"
    call :ordinary || exit /b 1
    if exist "%%~I" if not exist "%%~I\" exit /b 1
)
if "%phase%"=="install" if not exist "%dest%\agents\" (
    mkdir "%dest%\agents" || exit /b 1
)
for %%F in (%files%) do (
    set "file=%%F"
    call :one || exit /b 1
)
if "%phase%"=="install" echo %app% skill verified.
exit /b 0

:one
set "from=%source%\%file%"
set "to=%dest%\%file%"
if exist "%to%\" exit /b 1
for %%I in ("%to%") do set "attr=%%~aI"
call :ordinary || exit /b 1
if not defined attr set "attr=----------"
if exist "%to%" (
    "%SystemRoot%\System32\fc.exe" /b "%from%" "%to%" >nul
    if errorlevel 2 exit /b 1
    if not errorlevel 1 exit /b 0
    if not "%attr:r=%"=="%attr%" exit /b 1
)
if "%phase%"=="check" (
    if not exist "%to%" exit /b 0
    if not exist "%backup%\%app%\agents\" (
        mkdir "%backup%\%app%\agents" || exit /b 1
    )
    copy /b /y "%to%" "%backup%\%app%\%file%" >nul || exit /b 1
    "%SystemRoot%\System32\fc.exe" /b "%to%" "%backup%\%app%\%file%" >nul || exit /b 1
    exit /b 0
)
rem If the user has changed a file since the check, leave it alone.
if exist "%to%" (
    "%SystemRoot%\System32\fc.exe" /b "%to%" "%backup%\%app%\%file%" >nul || exit /b 1
)
copy /b /y "%from%" "%to%" >nul || exit /b 1
"%SystemRoot%\System32\fc.exe" /b "%from%" "%to%" >nul || exit /b 1
exit /b 0

:ordinary
rem Never write through junctions or symbolic links.
if not defined attr exit /b 0
if not "%attr:l=%"=="%attr%" exit /b 1
exit /b 0

:incomplete
echo The skill files are missing. Right-click the ZIP and choose Extract All.
echo Then double-click Install.bat in the extracted folder.
goto stop

:duplicate
echo Found two copies for Codex in "%codex%\skills" and "%old%\skills".
echo Keep just one claude-codex-bridge folder there and try again.
goto stop

:blocked
echo The backup folder is linked elsewhere. Use the skill-only download.
goto stop

:failed
echo Could not finish. Check that your skills folders are writable and not linked.
if defined dest echo Last folder checked: "%dest%"
if defined backup if exist "%backup%\" echo Previous files saved in "%backup%"

:stop
pause
exit /b 1
