# respaldo-whatsapp

Back up your WhatsApp from an Android phone connected over USB (no root needed),
organize it by contact, and browse the conversations in a local web viewer.

## Features

- Copies photos, videos, audio files, voice notes, documents and stickers.
- Decrypts the local backup with your 64-digit key.
- Creates one folder per contact or group, named with their name and number.
- Generates `visor.html` to read your chats in a browser, fully offline.

Works with both WhatsApp and WhatsApp Business.

> The script's messages and the viewer interface are currently in Spanish.

## Prerequisites

- A computer running Windows, macOS or Linux
- Python 3.11 or later
- ADB (Android Debug Bridge)
- Git (only to clone this repository)
- An Android phone with WhatsApp and a USB cable that supports data transfer
- Enough free disk space for your WhatsApp media (twice its size if your file
  system does not support hard links)

## 1. Install the required tools

### Windows (PowerShell)

**Automatic:** download or clone this repository and, from its folder, run the
command below. It installs Python, ADB and Git, and also does step 3 for you.

```powershell
powershell -ExecutionPolicy Bypass -File .\setup-windows.ps1
```

**Manual:**

```powershell
winget install Python.Python.3.13
winget install Google.PlatformTools
winget install Git.Git
```

Close PowerShell and open it again so the new commands are available. If the
phone is not detected later, install your manufacturer's USB driver.

### macOS

Install [Homebrew](https://brew.sh) if you don't have it:

```bash
/bin/bash -c "$(curl -fsSL https://raw.githubusercontent.com/Homebrew/install/HEAD/install.sh)"
```

Then:

```bash
brew install python git android-platform-tools
```

### Linux

Debian / Ubuntu:

```bash
sudo apt update
sudo apt install -y python3 python3-venv python3-pip git adb android-sdk-platform-tools-common
sudo usermod -aG plugdev $USER
```

Log out and back in after the last command. Ubuntu 22.04 and older ship a Python
version below 3.11, so you need to install a newer one.

Fedora:

```bash
sudo dnf install -y python3 git android-tools
```

Arch:

```bash
sudo pacman -S --needed python git android-tools android-udev
```

### Check the installation

```bash
adb version
python3 --version
```

On Windows use `py --version` instead of `python3 --version`.

## 2. Get the project

This is a private repository, so Git will ask you to sign in.

```bash
git clone https://github.com/AngelRodRo/respaldo-whatsapp.git
cd respaldo-whatsapp
```

## 3. Install the Python dependency (once)

The only external library is
[wa-crypt-tools](https://github.com/ElDavoo/wa-crypt-tools), installed in a
virtual environment.

Windows (PowerShell):

```powershell
py -m venv $HOME\wsp-venv
& $HOME\wsp-venv\Scripts\pip install wa-crypt-tools==0.1.0
```

macOS and Linux:

```bash
python3 -m venv ~/wsp-venv
~/wsp-venv/bin/pip install wa-crypt-tools==0.1.0
```

## 4. Prepare the phone

1. In WhatsApp, go to **Settings → Chats → Chat backup → End-to-end encrypted
   backup**. Turn it on, choose the **64-digit key** option, save the key
   somewhere safe and create a backup.
2. In Android, open **Settings → About phone** and tap **Build number** seven
   times to enable developer options.
3. In **Developer options**, turn on **USB debugging**.
4. Connect the phone, unlock it and accept the **Allow USB debugging** prompt.

Menu names vary slightly between Android and WhatsApp versions.

Check that the computer sees the phone:

```bash
adb devices
```

It should list one device with the status `device`. `unauthorized` means the
prompt on the phone has not been accepted. `no permissions` on Linux means the
udev rules or group membership from step 1 are not active yet.

## 5. Run it

Run these from the project folder.

Windows (PowerShell):

```powershell
& $HOME\wsp-venv\Scripts\python copiar_whatsapp.py --destino $HOME\respaldo_whatsapp
```

macOS and Linux:

```bash
~/wsp-venv/bin/python copiar_whatsapp.py --destino ~/respaldo_whatsapp
```

To copy only specific chats, add `--contacto` with a name (partial is fine) or a
phone number, once per chat:

```bash
~/wsp-venv/bin/python copiar_whatsapp.py --contacto "Ana" --contacto +18095550199
```

Only those chats and their files are saved. The backup holds every chat, so it
is deleted from the output folder when this option is used.

`--destino` sets the output folder. Run it again with the same folder to copy only
the files that are new or incomplete. The script asks for your 64-digit key while
it runs and does not store it. The key is not shown as you type; on Windows,
right-click to paste it. Press Enter without a key to copy only the files and
skip the chats.

When it finishes, open the `visor.html` file **inside the output folder**.

## Output

```
respaldo_whatsapp/
├── visor.html        # chat viewer
├── visor_datos/      # data used by the viewer
└── WhatsApp/
    ├── Contactos/    # one folder per chat, with chat.html and its files
    ├── Media/        # every file, grouped by type
    └── Databases/    # original encrypted backup
```

## Privacy

- Use it only on your own phone or with the owner's permission.
- The output is stored **unencrypted** on your computer. Don't save it in a folder
  synced to the cloud (OneDrive, iCloud Desktop and Documents, Dropbox).
- The decrypted database is deleted when the script ends, fails or is stopped with
  Ctrl+C. Closing the window or cutting the power can leave it behind.
- Attachments you received may be harmful: don't open programs or files you don't
  recognize.
- Never commit the output folder or your key to the repository.
- When you're done you can turn end-to-end encrypted backup off in WhatsApp and
  create a new backup.

## Status

Tested on macOS with a simulated phone, database and decryption. It has not been
tested yet with a real WhatsApp backup or on Windows or Linux.

## Limitations

- Only files still stored on the phone can be copied.
- The viewer does not show reactions, quoted replies or profile pictures.

Personal project, not affiliated with WhatsApp or Meta.
