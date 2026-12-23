const { defineConfig } = require('@playwright/test');

module.exports = defineConfig({
  testDir: '.',
  workers: 1,
  timeout: 60_000,
  use: { baseURL: 'http://localhost:8077', channel: 'chrome', viewport: { width: 1280, height: 860 } },
  webServer: {
    command: 'rm -rf /tmp/elearn-e2e && mkdir /tmp/elearn-e2e && python manage.py migrate -v0 && python manage.py demo && python manage.py runserver 8077 --noreload',
    cwd: '..',
    env: { DB_PATH: '/tmp/elearn-e2e/db.sqlite3', MEDIA_ROOT: '/tmp/elearn-e2e/media' },
    url: 'http://localhost:8077',
  },
});
