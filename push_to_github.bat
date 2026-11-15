@echo off
where git >nul 2>nul || set "PATH=%LOCALAPPDATA%\Microsoft\WinGet\Packages\Git.MinGit_Microsoft.Winget.Source_8wekyb3d8bbwe\cmd;%PATH%"
echo ================================================================
echo    Push SquareFeet CRM to GitHub (For Free Render.com Hosting)
echo ================================================================
echo.
set /p REPO_URL="Enter your GitHub repository URL (e.g. https://github.com/your-name/squarefeet-crm.git): "
if "%REPO_URL%"=="" (
    echo [!] No URL entered. Exiting.
    pause
    exit /b 1
)

git remote remove origin 2>nul
git remote add origin %REPO_URL%
git branch -M main
echo [*] Pushing code to GitHub...
git push -u origin main

if %ERRORLEVEL% EQU 0 (
    echo.
    echo ================================================================
    echo  SUCCESS! Your repository has been pushed to GitHub.
    echo.
    echo  Next Step:
    echo  1. Go to https://render.com
    echo  2. Click "New +" -> "Blueprint"
    echo  3. Select your repository
    echo  4. Render will read render.yaml and deploy your free server!
    echo ================================================================
) else (
    echo [!] Push failed. Please check your GitHub repository URL and credentials.
)
pause
