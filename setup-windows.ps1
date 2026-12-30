# Installs everything needed to run copiar_whatsapp.py on Windows.
$ErrorActionPreference = "Stop"

if (-not (Get-Command winget -ErrorAction SilentlyContinue)) {
    throw "winget was not found. Install 'App Installer' from the Microsoft Store and run this again."
}

foreach ($package in "Python.Python.3.13", "Google.PlatformTools", "Git.Git") {
    Write-Host "`nChecking $package... (if winget asks about its terms, answer Y or N)"
    # The output is not hidden: winget may be waiting for an answer.
    winget list --id $package --exact
    if ($LASTEXITCODE -eq 0) {
        Write-Host "$package is already installed."
        continue
    }
    winget install --id $package --exact
    if ($LASTEXITCODE -ne 0) { throw "Could not install $package." }
}

# Reload PATH so the new commands work in this window.
$env:Path = [Environment]::GetEnvironmentVariable("Path", "Machine") + ";" +
            [Environment]::GetEnvironmentVariable("Path", "User")

py -3.13 -m venv "$HOME\wsp-venv"
if ($LASTEXITCODE -ne 0) { throw "Could not create the virtual environment." }

& "$HOME\wsp-venv\Scripts\python.exe" -m pip install wa-crypt-tools
if ($LASTEXITCODE -ne 0) { throw "Could not install wa-crypt-tools." }

adb version
Write-Host "`nSetup complete. Connect your phone and run:"
Write-Host '& $HOME\wsp-venv\Scripts\python copiar_whatsapp.py --destino $HOME\Desktop\respaldo_whatsapp'
