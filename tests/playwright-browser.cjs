const fs = require('node:fs');
const os = require('node:os');
const path = require('node:path');

function isExistingFile(filePath) {
  if (!filePath) return false;
  try {
    return fs.statSync(filePath).isFile();
  } catch {
    return false;
  }
}

function resolvePlaywright() {
  return require(process.env.PLAYWRIGHT_MODULE || 'playwright');
}

function resolveEgoLiteExecutable() {
  const candidates = [
    process.env.SAGE_EGO_LITE_PATH,
    '/Applications/ego lite.app/Contents/MacOS/ego lite',
    '/Applications/Ego Lite.app/Contents/MacOS/Ego Lite',
    path.join(os.homedir(), 'Applications/ego lite.app/Contents/MacOS/ego lite'),
    path.join(os.homedir(), 'Applications/Ego Lite.app/Contents/MacOS/Ego Lite'),
  ].filter(Boolean);
  for (const candidate of candidates) {
    if (isExistingFile(candidate)) {
      return candidate;
    }
  }
  return null;
}

function resolveBrowserExecutable() {
  const browserApp = (process.env.SAGE_BROWSER_APP || '').trim().toLowerCase();
  if (
    process.env.SAGE_PLAYWRIGHT_BUNDLED_CHROMIUM === '1' ||
    browserApp === 'bundled'
  ) {
    return null;
  }
  if (browserApp === 'ego-lite') {
    const executable = resolveEgoLiteExecutable();
    if (!executable) {
      throw new Error(
        'SAGE_BROWSER_APP=ego-lite requested but Ego Lite executable was not found',
      );
    }
    return executable;
  }
  if (process.platform === 'darwin') {
    return resolveEgoLiteExecutable();
  }
  const explicitPath = process.env.SAGE_EGO_LITE_PATH;
  return isExistingFile(explicitPath) ? explicitPath : null;
}

function useSystemChrome() {
  return false;
}

function buildLaunchOptions(extraOptions = {}) {
  const options = {...extraOptions};
  if (typeof options.channel === 'string' && options.channel.toLowerCase() === 'chrome') {
    delete options.channel;
  }
  if (!options.executablePath) {
    const executablePath = resolveBrowserExecutable();
    if (executablePath) {
      options.executablePath = executablePath;
    }
  }
  return options;
}

function launchBrowser(extraOptions = {}) {
  const {chromium} = resolvePlaywright();
  return chromium.launch(buildLaunchOptions(extraOptions));
}

function launchPersistentBrowser(userDataDir, extraOptions = {}) {
  const {chromium} = resolvePlaywright();
  const dir = userDataDir || fs.mkdtempSync(path.join(os.tmpdir(), 'sage-pw-ego-'));
  return chromium.launchPersistentContext(dir, buildLaunchOptions(extraOptions));
}

module.exports = {
  resolvePlaywright,
  resolveEgoLiteExecutable,
  resolveBrowserExecutable,
  useSystemChrome,
  launchBrowser,
  launchPersistentBrowser,
};
