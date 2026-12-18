@echo off
setlocal EnableDelayedExpansion
REM ===========================================================================
REM  My-IDM - one-shot release script
REM
REM  Builds my-idm.exe (PyInstaller), bundles the latest AnimePahe
REM  Downloader build next to it, and produces:
REM      dist\release\my-idm-YYYY.MM.DD.zip   (portable, combined)
REM      dist\release\my-idm-YYYY.MM.DD.msi   (per-user install, combined)
REM  then (unless --dry-run) tags YYYY.MM.DD in this repo, pushes the tag,
REM  and creates a GitHub release titled my-idm-YYYY.MM.DD with both assets.
REM  The animepahe-downloader release itself is made by that repo's own
REM  scripts\release.bat; this script consumes its latest build.
REM
REM  Usage:
REM      scripts\release.bat [--dry-run] [--skip-msi] [--skip-animepahe]
REM                          [--prune-old] [--date YYYY.MM.DD]
REM
REM    --dry-run         Build zip/msi only; print the tag/push/upload
REM                      commands that would run. Nothing is tagged/uploaded.
REM    --skip-msi        Skip the MSI (zip only). Requires no WiX download.
REM    --skip-animepahe  Release My-IDM alone, without the bundled
REM                      AnimePahe Downloader executables.
REM    --prune-old       Delete all existing GitHub releases (and their tags,
REM                      including %TAG% if re-releasing) before uploading.
REM    --date            Release date/tag. Default: today (yyyy.MM.dd).
REM
REM  The AnimePahe stage is resolved in this order:
REM    1. %ANIMEPAHE_STAGE% environment variable (a staged animepahe folder)
REM    2. ..\animepahe-downloader\dist\release\animepahe-downloader-<date>
REM       (or the newest animepahe-downloader-* stage there) - a local
REM       animepahe release build that has not been uploaded yet
REM    3. the latest animepahe-downloader GitHub release zip, via gh
REM
REM  Requirements: Python on PATH, git. For a full release: gh CLI,
REM  authenticated (`gh auth login`). WiX v3 binaries are downloaded into
REM  .release-tools\ on first MSI build (or put candle.exe on PATH).
REM  A full release refuses a dirty working tree and an existing tag -
REM  build from a committed HEAD.
REM ===========================================================================

set "DRY_RUN=0"
set "SKIP_MSI=0"
set "SKIP_AP=0"
set "PRUNE_OLD=0"
set "REL_DATE="

REM Resolve the repo root BEFORE shift mutates %0 (shift moves the next
REM argument into %0, which would corrupt %~dp0 below).
set "ROOT=%~dp0.."
for %%I in ("%ROOT%") do set "ROOT=%%~fI"
pushd "%ROOT%" || goto :fail_early

:parse_args
if "%~1"=="" goto :args_done
if /I "%~1"=="--dry-run" (set "DRY_RUN=1" & shift & goto :parse_args)
if /I "%~1"=="--skip-msi" (set "SKIP_MSI=1" & shift & goto :parse_args)
if /I "%~1"=="--skip-animepahe" (set "SKIP_AP=1" & shift & goto :parse_args)
if /I "%~1"=="--prune-old" (set "PRUNE_OLD=1" & shift & goto :parse_args)
if /I "%~1"=="--date" (
    if "%~2"=="" (echo ERROR: --date requires a YYYY.MM.DD value & goto :fail_early)
    set "REL_DATE=%~2"
    shift
    shift
    goto :parse_args
)
echo Unknown argument: %~1 & goto :fail_early
:args_done

set "PRODUCT=my-idm"
if not defined REL_DATE for /f "usebackq delims=" %%D in (`powershell -NoProfile -Command "[DateTime]::Now.ToString('yyyy.MM.dd')"`) do set "REL_DATE=%%D"
powershell -NoProfile -Command "if ('%REL_DATE%' -notmatch '^\d{4}\.\d{2}\.\d{2}$') { exit 1 }"
if errorlevel 1 (echo ERROR: --date must be YYYY.MM.DD, got "%REL_DATE%" & goto :fail)

set "TAG=%REL_DATE%"
set "STAGE_DIR=dist\release\%PRODUCT%-%REL_DATE%"
set "BUILD_DIR=build\release"
set "ZIP_FILE=dist\release\%PRODUCT%-%REL_DATE%.zip"
set "MSI_FILE=dist\release\%PRODUCT%-%REL_DATE%.msi"
REM MSI ProductVersion is major.minor.build with small fields; the date maps
REM to 1.0.<build> where build = (year-2000)*372 + month*31 + day (<= 65535
REM until the year 2176), monotonic in the release date.
for /f "usebackq delims=" %%N in (`powershell -NoProfile -Command "$p='%REL_DATE%'.Split('.'); [string]((([int]$p[0]-2000)*372)+([int]$p[1]*31)+[int]$p[2])"`) do set "MSI_BUILD=%%N"

echo === My-IDM release %REL_DATE% (dry-run=%DRY_RUN%, skip-msi=%SKIP_MSI%, skip-animepahe=%SKIP_AP%, prune-old=%PRUNE_OLD%) ===
echo Root: %CD%

REM --- preflight -------------------------------------------------------------
where python >nul 2>&1 || (echo ERROR: python not on PATH & goto :fail)
where git >nul 2>&1 || (echo ERROR: git not on PATH & goto :fail)
if "%DRY_RUN%"=="0" (
    where gh >nul 2>&1 || (echo ERROR: gh CLI not on PATH - needed to publish the release & goto :fail)
    gh auth status >nul 2>&1 || (echo ERROR: gh is not authenticated - run: gh auth login & goto :fail)
    git status --porcelain | findstr . >nul && (echo ERROR: working tree is dirty - commit or stash first & goto :fail)
    if "%PRUNE_OLD%"=="0" (
        git rev-parse -q --verify "refs/tags/%TAG%" >nul 2>&1 && (echo ERROR: tag %TAG% already exists locally & goto :fail)
        git ls-remote --tags origin "refs/tags/%TAG%" | findstr . >nul && (echo ERROR: tag %TAG% already exists on origin & goto :fail)
    )
)

REM --- resolve the animepahe stage ---------------------------------------------
set "AP_STAGE="
if "%SKIP_AP%"=="1" goto :ap_done
if defined ANIMEPAHE_STAGE set "AP_STAGE=%ANIMEPAHE_STAGE%"
if not defined AP_STAGE if exist "%ROOT%\..\animepahe-downloader\dist\release\animepahe-downloader-%REL_DATE%\animepahe-downloader.exe" set "AP_STAGE=%ROOT%\..\animepahe-downloader\dist\release\animepahe-downloader-%REL_DATE%"
if not defined AP_STAGE for /d %%D in ("%ROOT%\..\animepahe-downloader\dist\release\animepahe-downloader-*") do set "AP_STAGE=%%D"
if not defined AP_STAGE (
    where gh >nul 2>&1 || (echo ERROR: gh CLI not on PATH - needed to fetch the latest animepahe-downloader release ^(or set ANIMEPAHE_STAGE^) & goto :fail)
    echo --- Downloading latest animepahe-downloader release from GitHub ---
    if exist "build\ap-latest" rmdir /s /q "build\ap-latest"
    mkdir "build\ap-latest" || goto :fail
    gh release download --repo rakeshmalik91/animepahe-downloader --pattern "animepahe-downloader-*.zip" --dir "build\ap-latest" || goto :fail
    powershell -NoProfile -Command "Expand-Archive 'build\ap-latest\animepahe-downloader-*.zip' -DestinationPath 'build\ap-latest\extracted' -Force" || goto :fail
    for /d %%D in ("build\ap-latest\extracted\animepahe-downloader-*") do set "AP_STAGE=%%D"
)
if not defined AP_STAGE (echo ERROR: no animepahe build found - run ..\animepahe-downloader\scripts\release.bat first, or set ANIMEPAHE_STAGE & goto :fail)
if not exist "%AP_STAGE%\animepahe-downloader.exe" (echo ERROR: %AP_STAGE% is not an animepahe stage ^(animepahe-downloader.exe missing^) & goto :fail)
if not exist "%AP_STAGE%\animepahe-downloader-gui.exe" (echo ERROR: %AP_STAGE% is not an animepahe stage ^(animepahe-downloader-gui.exe missing^) & goto :fail)
echo AnimePahe stage: %AP_STAGE%
:ap_done

REM --- dependencies --------------------------------------------------------------
echo --- Installing build dependencies ---
python -m pip install -q -r requirements.txt -r packaging\requirements-build.txt || goto :fail

REM --- version info ----------------------------------------------------------------
python packaging\make_version_info.py --product my-idm --date %REL_DATE% --out %BUILD_DIR%\ver-myidm.txt || goto :fail
python packaging\update_version.py --date %REL_DATE% --file my_idm\__init__.py || goto :fail

REM --- compile -----------------------------------------------------------------------
REM --collect-data my_idm.resources is load-bearing: logo.ico/png and
REM check.svg are package data PyInstaller does not collect on its own, and
REM without them get_app_icon() is null in the frozen app - no taskbar icon
REM and an invisible tray icon (the 2026.12.13 MSI shipped exactly that).
echo --- Building my-idm.exe ---
python -m PyInstaller --noconfirm --clean --onedir --windowed ^
    --name my-idm --icon packaging\my-idm.ico ^
    --version-file %BUILD_DIR%\ver-myidm.txt --paths . ^
    --collect-all yt_dlp --hidden-import libtorrent --collect-data my_idm.resources ^
    --add-data "browser_extension;browser_extension" --add-data "assets\strip_keywords.txt;assets" ^
    --workpath %BUILD_DIR%\pyi-myidm --distpath dist\build-myidm run.pyw || goto :fail

REM --- stage ---------------------------------------------------------------------------
echo --- Staging %STAGE_DIR% ---
if exist "%STAGE_DIR%" rmdir /s /q "%STAGE_DIR%"
mkdir "%STAGE_DIR%" || goto :fail
xcopy /e /i /q /y dist\build-myidm\my-idm\* "%STAGE_DIR%\" >nul || goto :fail
if exist LICENSE copy /y LICENSE "%STAGE_DIR%\LICENSE.txt" >nul
if "%SKIP_AP%"=="0" (
    mkdir "%STAGE_DIR%\animepahe-downloader" || goto :fail
    xcopy /e /i /q /y "%AP_STAGE%\*" "%STAGE_DIR%\animepahe-downloader\" >nul || goto :fail
    if exist "%AP_STAGE%\LICENSE.txt" copy /y "%AP_STAGE%\LICENSE.txt" "%STAGE_DIR%\LICENSE-animepahe-downloader.txt" >nul
)

REM --- zip -------------------------------------------------------------------------------
echo --- Creating %ZIP_FILE% ---
powershell -NoProfile -Command "Compress-Archive -Path '%STAGE_DIR%' -CompressionLevel Optimal -DestinationPath '%ZIP_FILE%' -Force" || goto :fail

REM --- msi -------------------------------------------------------------------------------
if "%SKIP_MSI%"=="0" (
    call :build_msi || goto :fail
) else (
    echo --- Skipping MSI ^(--skip-msi^) ---
)

echo Release artifacts:
if exist "%ZIP_FILE%" echo   %ZIP_FILE%
if "%SKIP_MSI%"=="0" if exist "%MSI_FILE%" echo   %MSI_FILE%

REM --- tag + publish -----------------------------------------------------------------------
if "%DRY_RUN%"=="1" (
    echo.
    echo === DRY RUN: nothing tagged or uploaded. Would run: ===
    if "%PRUNE_OLD%"=="1" (
        echo   [prune-old] delete all existing GitHub releases ^& cleanup tags
    )
    echo   git tag %TAG%
    echo   git push origin %TAG%
    if "%SKIP_MSI%"=="0" (
        echo   gh release create %TAG% --verify-tag --title "%PRODUCT%-%REL_DATE%" --notes-file ^<notes^> "%ZIP_FILE%" "%MSI_FILE%"
    ) else (
        echo   gh release create %TAG% --verify-tag --title "%PRODUCT%-%REL_DATE%" --notes-file ^<notes^> "%ZIP_FILE%"
    )
    goto :done
)

set "NOTES=%BUILD_DIR%\release-notes.md"
echo ## %PRODUCT% %REL_DATE% > "%NOTES%"
echo. >> "%NOTES%"
if "%SKIP_AP%"=="0" (
    echo Bundles AnimePahe Downloader from stage: %AP_STAGE% >> "%NOTES%"
    echo. >> "%NOTES%"
)
git describe --tags --abbrev=0 --match "[0-9]*.[0-9]*.[0-9]*" > "%BUILD_DIR%\prev-tag.txt" 2>nul
set "PREV_TAG="
if exist "%BUILD_DIR%\prev-tag.txt" set /p PREV_TAG=<"%BUILD_DIR%\prev-tag.txt"
if defined PREV_TAG (
    echo Changes since %PREV_TAG%: >> "%NOTES%"
    git log --pretty=format:"- %%s (%%h)" %PREV_TAG%..HEAD >> "%NOTES%" || goto :fail
) else (
    echo Recent changes: >> "%NOTES%"
    git log --pretty=format:"- %%s (%%h)" -20 >> "%NOTES%" || goto :fail
)
echo. >> "%NOTES%"

if "%PRUNE_OLD%"=="1" (
    echo --- Pruning existing GitHub releases and tags ^(--prune-old^) ---
    for /f "usebackq delims=" %%R in (`gh release list --limit 1000 --json tagName -q ".[].tagName"`) do (
        echo   Deleting release %%R...
        gh release delete "%%R" --yes --cleanup-tag || goto :fail
    )
    git rev-parse -q --verify "refs/tags/%TAG%" >nul 2>&1 && (
        git tag -d "%TAG%" >nul || goto :fail
    )
    git ls-remote --tags origin "refs/tags/%TAG%" | findstr . >nul && (
        git push origin ":refs/tags/%TAG%" || goto :fail
    )
)

echo --- Tagging %TAG% and publishing the GitHub release ---
git tag %TAG% || goto :fail
git push origin %TAG% || goto :fail
if "%SKIP_MSI%"=="0" (
    gh release create %TAG% --verify-tag --title "%PRODUCT%-%REL_DATE%" --notes-file "%NOTES%" "%ZIP_FILE%" "%MSI_FILE%" || goto :fail
) else (
    gh release create %TAG% --verify-tag --title "%PRODUCT%-%REL_DATE%" --notes-file "%NOTES%" "%ZIP_FILE%" || goto :fail
)
echo Release %PRODUCT%-%REL_DATE% published.
goto :done

REM --- WiX MSI build (subroutine) ----------------------------------------------------------
:build_msi
set "WIX_DIR="
where candle.exe >nul 2>&1 && set "WIX_DIR=."
if not defined WIX_DIR if exist ".release-tools\wix3\candle.exe" set "WIX_DIR=.release-tools\wix3"
if not defined WIX_DIR (
    echo --- Fetching WiX Toolset v3.14.1 binaries into .release-tools\wix3 ---
    powershell -NoProfile -Command "New-Item -ItemType Directory -Force '.release-tools\wix3' | Out-Null; Invoke-WebRequest -Uri 'https://github.com/wixtoolset/wix3/releases/download/wix3141rtm/wix314-binaries.zip' -OutFile '.release-tools\wix3.zip'; Expand-Archive '.release-tools\wix3.zip' -DestinationPath '.release-tools\wix3' -Force" || exit /b 1
    set "WIX_DIR=.release-tools\wix3"
)
echo --- Harvesting staged files with heat ---
REM -var makes heat emit Source="$(var.StageDir)\..." instead of a literal
REM SourceDir\... path; candle then substitutes the staged folder via
REM -dStageDir below, so the compile works from any directory.
"%WIX_DIR%\heat.exe" dir "%CD%\%STAGE_DIR%" -cg Files -dr INSTALLDIR -out "%BUILD_DIR%\files.wxs" -srd -gg -scom -sreg -var var.StageDir || exit /b 1
echo --- Compiling %MSI_FILE% (version 1.0.%MSI_BUILD%) ---
"%WIX_DIR%\candle.exe" -dProductVersion=1.0.%MSI_BUILD% -out "%BUILD_DIR%\product.wixobj" packaging\product.wxs || exit /b 1
"%WIX_DIR%\candle.exe" -dStageDir="%CD%\%STAGE_DIR%" -out "%BUILD_DIR%\files.wixobj" "%BUILD_DIR%\files.wxs" || exit /b 1
REM -sval: heat-harvested components trip ICE38/ICE91 by construction in a
REM per-user install (file KeyPaths under the user profile); the install is
REM functional, so validation is suppressed rather than fought.
"%WIX_DIR%\light.exe" -sval -o "%MSI_FILE%" "%BUILD_DIR%\product.wixobj" "%BUILD_DIR%\files.wixobj" || exit /b 1
for %%P in ("%MSI_FILE%") do if exist "%%~dpP%%~nP.wixpdb" del /q "%%~dpP%%~nP.wixpdb"
exit /b 0

:done
popd
exit /b 0

:fail
echo.
echo *** Release script failed ***
popd
exit /b 1

:fail_early
echo.
echo *** Release script failed ***
exit /b 1
