@echo off
echo Building GravFall v3.0...

REM Step 1: Assemble the .asm file
ml /c /coff /Fo build\gravfall.obj asm\gravfall.asm
if errorlevel 1 goto error

REM Step 2: Link the object file
link /subsystem:console /out:build\gravfall.exe build\gravfall.obj kernel32.lib user32.lib
if errorlevel 1 goto error

REM Step 3: Build the bridge verification tool
cl bridge\bridge.c /Fe:bridge\bridge.exe
if errorlevel 1 goto error

echo.
echo Build SUCCESS.
echo.
echo Run order:
echo   1.  build\gravfall.exe        (keep this window open)
echo   2.  python python\main.py     (in a second window)
goto end

:error
echo.
echo BUILD FAILED. Check errors above.

:end
pause
