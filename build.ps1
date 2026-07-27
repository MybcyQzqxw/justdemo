# Build gui.py into a single exe, then ask whether to open the dist folder

# Remove old build artifacts so the exe is generated fresh every time
Remove-Item "$PSScriptRoot\build" -Recurse -Force -ErrorAction SilentlyContinue
Remove-Item "$PSScriptRoot\dist" -Recurse -Force -ErrorAction SilentlyContinue
Remove-Item "$PSScriptRoot\JustDemo.spec" -Force -ErrorAction SilentlyContinue

pyinstaller --noconfirm --onefile --windowed --icon favicon.ico --name JustDemo --add-data "favicon.ico;." gui.py

if ($LASTEXITCODE -eq 0) {
    Write-Host "Build succeeded: $PSScriptRoot\dist\JustDemo.exe" -ForegroundColor Green
    $answer = Read-Host "Open the dist folder? (Y/N)"
    if ($answer -match '^[Yy]') {
        Invoke-Item "$PSScriptRoot\dist"
    }
} else {
    Write-Host "Build failed, exit code: $LASTEXITCODE" -ForegroundColor Red
}
