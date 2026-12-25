const fs = require('node:fs');

const MACOS_CHROME_PATH = '/Applications/Google Chrome.app/Contents/MacOS/Google Chrome';

function resolvePlaywright() {
  return require(process.env.PLAYWRIGHT_MODULE || 'playwright');
}

function useSystemChrome() {
  return (
    process.env.SAGE_PLAYWRIGHT_BUNDLED_CHROMIUM !== '1' &&
    process.platform === 'darwin' &&
    fs.existsSync(MACOS_CHROME_PATH)
  );
}

function launchBrowser(extraOptions = {}) {
  const {chromium} = resolvePlaywright();
  const options = useSystemChrome()
    ? {...extraOptions, channel: 'chrome'}
    : extraOptions;
  return chromium.launch(options);
}

module.exports = {resolvePlaywright, useSystemChrome, launchBrowser};
