@echo off
where git >nul 2>nul || set "PATH=%LOCALAPPDATA%\Microsoft\WinGet\Packages\Git.MinGit_Microsoft.Winget.Source_8wekyb3d8bbwe\cmd;%PATH%"
echo ================================================================
echo    Push SquareFeet CRM to GitHub (For Free Render.com Hosting)
echo ================================================================
echo.
echo Target GitHub Repository: https://github.com/murali138/CRM.git
echo.
set REPO_URL=https://github.com/murali138/CRM.git
set /p USER_URL="Press [ENTER] to push to above URL, or enter another repository: "
if not "%USER_URL%"=="" set REPO_URL=%USER_URL%

git remote remove origin 2>nul
git remote add origin %REPO_URL%
git branch -M main
echo.
echo [*] Pushing code to GitHub (%REPO_URL%)...
echo [*] A browser sign-in window will open. Click 'Sign in with your browser' to authorize.
echo.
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
