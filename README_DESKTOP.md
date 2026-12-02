# Desktop app (Electron) - how to run and build

Run these on your Windows PC. Replace the files in your project folder first
(choose "Replace the files in the destination"). New: run_server.py, sis-server.spec, desktop\

## 1. Check nothing broke
    venv\Scripts\activate
    python manage.py test

## 2. Install the desktop tools (once)
    cd desktop
    npm install --save-dev electron electron-builder bootstrap
    npm run vendor

`npm run vendor` copies Bootstrap into static\vendor so the app works with no internet.

## 3. Try the desktop app (development mode)
    npm start

A window opens, shows "Starting...", then the system. In this mode it uses the venv and the
data\ folder in your project, so you see the test data you already made.

## 4. Build the Windows installer
    cd ..
    venv\Scripts\activate
    pip install pyinstaller
    cd desktop
    npm run build:server
    npm run dist

The installer appears in desktop\release\ ("Sales and Inventory System Setup 1.0.0.exe").
Run it on any 64-bit Windows 10/11 PC. The installed app keeps its data in
%APPDATA%\Sales and Inventory System\data (File > Open data folder inside the app).
A new installation starts empty and shows the first-run setup page.

## If something goes wrong
- Window says the system could not start: open data\server.log (File > Open data folder).
- "Cannot create symbolic link" while building: turn on Windows Developer Mode, or run the terminal as Administrator, then repeat npm run dist.
- build:server fails: send the last 30 lines. If it complains about Python 3.15, run: pip install --upgrade pyinstaller
- Windows SmartScreen "Windows protected your PC": click More info, then Run anyway (the app is not code-signed).
- Antivirus flags the installer: this sometimes happens with PyInstaller programs; add an exception.
