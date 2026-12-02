const { app, BrowserWindow, Menu, dialog, shell } = require("electron");
const { spawn, execSync } = require("child_process");
const fs = require("fs");
const http = require("http");
const net = require("net");
const path = require("path");

const isDev = !app.isPackaged;
const APP_NAME = "Sales and Inventory System";

let mainWindow = null;
let serverProcess = null;
let port = 0;
let origin = "";
let quitting = false;
let lastServerOutput = "";

// ---------- where the Django server lives ----------
function serverSettings() {
  if (isDev) {
    // npm start: run run_server.py from the project folder with its own virtual environment.
    const root = path.resolve(__dirname, "..");
    const python =
      process.platform === "win32"
        ? path.join(root, "venv", "Scripts", "python.exe")
        : path.join(root, "venv", "bin", "python");
    return { command: python, args: [path.join(root, "run_server.py")], cwd: root, dataDir: path.join(root, "data") };
  }
  // Installed app: the PyInstaller-built server sits in resources/server.
  const dir = path.join(process.resourcesPath, "server");
  return {
    command: path.join(dir, "sis-server.exe"),
    args: [],
    cwd: dir,
    dataDir: path.join(app.getPath("userData"), "data"),
  };
}

function getFreePort() {
  return new Promise((resolve, reject) => {
    const probe = net.createServer();
    probe.on("error", reject);
    probe.listen(0, "127.0.0.1", () => {
      const { port: free } = probe.address();
      probe.close(() => resolve(free));
    });
  });
}

function startServer(settings) {
  fs.mkdirSync(settings.dataDir, { recursive: true });
  serverProcess = spawn(settings.command, settings.args, {
    cwd: settings.cwd,
    windowsHide: true,
    env: {
      ...process.env,
      SIS_PORT: String(port),
      SIS_DEBUG: "0",
      SIS_DATA_DIR: settings.dataDir,
      PYTHONUNBUFFERED: "1",
      PYTHONIOENCODING: "utf-8",
    },
  });
  const remember = (chunk) => {
    lastServerOutput = (lastServerOutput + chunk.toString()).slice(-2000);
  };
  serverProcess.stdout.on("data", remember);
  serverProcess.stderr.on("data", remember);
  serverProcess.on("error", (error) => {
    if (quitting) return;
    dialog.showErrorBox(APP_NAME, `The system could not start:\n${error.message}\n\nLooked for: ${settings.command}`);
    app.quit();
  });
  serverProcess.on("exit", (code) => {
    if (quitting) return;
    dialog.showErrorBox(
      APP_NAME,
      `The system stopped unexpectedly (code ${code}).\n\n${lastServerOutput}\n\nLog file: ${path.join(settings.dataDir, "server.log")}`
    );
    app.quit();
  });
}

function stopServer() {
  if (!serverProcess || serverProcess.killed) return;
  try {
    if (process.platform === "win32") {
      execSync(`taskkill /pid ${serverProcess.pid} /T /F`, { windowsHide: true, stdio: "ignore" });
    } else {
      serverProcess.kill();
    }
  } catch (error) {
    /* already gone */
  }
}

function waitForServer(timeoutMs = 60000) {
  const started = Date.now();
  return new Promise((resolve, reject) => {
    const attempt = () => {
      const request = http.get({ host: "127.0.0.1", port, path: "/accounts/login/", timeout: 2000 }, (response) => {
        response.resume();
        resolve();
      });
      request.on("error", retry);
      request.on("timeout", () => {
        request.destroy();
        retry();
      });
    };
    const retry = () => {
      if (Date.now() - started > timeoutMs) reject(new Error("The system took too long to start."));
      else setTimeout(attempt, 300);
    };
    attempt();
  });
}

// ---------- window and menu ----------
function createWindow() {
  mainWindow = new BrowserWindow({
    width: 1280,
    height: 800,
    minWidth: 900,
    minHeight: 600,
    show: false,
    title: APP_NAME,
    backgroundColor: "#f8f9fa",
    icon: path.join(__dirname, "icon.png"),
    webPreferences: { contextIsolation: true, nodeIntegration: false, sandbox: true },
  });
  mainWindow.loadFile(path.join(__dirname, "loading.html"));
  mainWindow.once("ready-to-show", () => mainWindow.show());
  mainWindow.on("closed", () => {
    mainWindow = null;
  });

  // Receipts open in a small window; anything outside the system opens in the normal browser.
  mainWindow.webContents.setWindowOpenHandler(({ url }) => {
    if (origin && url.startsWith(origin)) {
      return { action: "allow", overrideBrowserWindowOptions: { width: 440, height: 760, autoHideMenuBar: true } };
    }
    shell.openExternal(url);
    return { action: "deny" };
  });
  mainWindow.webContents.on("will-navigate", (event, url) => {
    if (!url.startsWith(origin) && !url.startsWith("file://")) {
      event.preventDefault();
      shell.openExternal(url);
    }
  });
}

function buildMenu(dataDir) {
  const template = [
    {
      label: "File",
      submenu: [
        { label: "Open data folder", click: () => shell.openPath(dataDir) },
        {
          label: "Open backups folder",
          click: () => {
            const folder = path.join(dataDir, "backups");
            fs.mkdirSync(folder, { recursive: true });
            shell.openPath(folder);
          },
        },
        { type: "separator" },
        { role: "quit" },
      ],
    },
    {
      label: "View",
      submenu: [
        { role: "reload" },
        { role: "zoomIn" },
        { role: "zoomOut" },
        { role: "resetZoom" },
        { role: "togglefullscreen" },
        ...(isDev ? [{ role: "toggleDevTools" }] : []),
      ],
    },
    {
      label: "Help",
      submenu: [
        {
          label: "About",
          click: () =>
            dialog.showMessageBox({
              type: "info",
              title: APP_NAME,
              message: `${APP_NAME} ${app.getVersion()}`,
              detail: `Your data is stored in:\n${dataDir}`,
            }),
        },
      ],
    },
  ];
  Menu.setApplicationMenu(Menu.buildFromTemplate(template));
}

// ---------- start up ----------
if (!app.requestSingleInstanceLock()) {
  app.quit();
} else {
  app.on("second-instance", () => {
    if (mainWindow) {
      if (mainWindow.isMinimized()) mainWindow.restore();
      mainWindow.focus();
    }
  });

  app.whenReady().then(async () => {
    const settings = serverSettings();
    buildMenu(settings.dataDir);
    port = await getFreePort();
    origin = `http://127.0.0.1:${port}/`;
    createWindow();
    startServer(settings);
    try {
      await waitForServer();
      if (mainWindow) mainWindow.loadURL(origin);
    } catch (error) {
      dialog.showErrorBox(
        APP_NAME,
        `${error.message}\n\n${lastServerOutput}\n\nLog file: ${path.join(settings.dataDir, "server.log")}`
      );
      app.quit();
    }
  });

  app.on("before-quit", () => {
    quitting = true;
  });
  app.on("will-quit", stopServer);
  app.on("window-all-closed", () => app.quit());
}
