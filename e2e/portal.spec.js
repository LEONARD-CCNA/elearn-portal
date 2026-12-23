const path = require('path');
const { test, expect } = require('@playwright/test');

const signIn = async (page, who) => {
  await page.goto('/accounts/login/');
  await page.getByLabel('Email').fill(`${who}@example.com`);
  await page.getByLabel('Password').fill('demo-password-1');
  await page.locator('main').getByRole('button', { name: 'Sign in' }).click();
  await expect(page.getByRole('button', { name: 'Sign out' })).toBeVisible();
};
const shot = (page, name) => page.screenshot({ path: `shots/${name}.png` });

test('a student takes the whole course and gets a certificate', async ({ page }) => {
  await signIn(page, 'student');
  await shot(page, 'home');
  await page.getByRole('link', { name: 'How networks work' }).click();
  await page.getByRole('button', { name: 'Join this course' }).click();
  await page.getByRole('button', { name: 'I have read this' }).click();

  const video = page.locator('video');
  await expect.poll(() => video.evaluate((v) => v.readyState)).toBeGreaterThan(0);
  // Skipping to the end does not count as watching.
  await video.evaluate(async (v) => { v.muted = true; v.currentTime = v.duration - 1; await v.play(); });
  await expect.poll(() => video.evaluate((v) => v.ended)).toBe(true);
  await expect(page.locator('#watched')).toHaveText(/^\d%/);
  await shot(page, 'lesson');
  await video.evaluate(async (v) => { v.playbackRate = 2; v.currentTime = 0; await v.play(); });
  await expect(page.locator('#watched')).toHaveText('You have watched this video.', { timeout: 30_000 });

  await page.getByRole('link', { name: 'IP addresses and masks →' }).click();
  await page.getByLabel('32', { exact: true }).check();
  await page.getByLabel('192.168.5', { exact: true }).check();
  await shot(page, 'quiz');
  await page.getByRole('button', { name: 'Check my answers' }).click();
  await expect(page.getByRole('status').first()).toHaveText('You scored 100%. That is a pass.');
  await page.getByRole('link', { name: 'Your certificate' }).click();
  await expect(page.getByRole('heading', { name: 'Kiptoo Student' })).toBeVisible();
  await shot(page, 'certificate');
});

test('a teacher adds a video lesson', async ({ page }) => {
  await signIn(page, 'teacher');
  await page.getByRole('link', { name: 'Teach' }).click();
  await page.getByRole('link', { name: 'How networks work' }).click();
  await page.getByRole('link', { name: 'Add a lesson to Addresses' }).click();
  await page.getByLabel('Title').fill('Watch again');
  await page.getByLabel('Video (MP4)').setInputFiles(path.join(__dirname, 'package.json'));
  await page.getByRole('button', { name: 'Save lesson' }).click();
  await expect(page.getByText('Upload the video as an MP4 file.')).toBeVisible();
  await page.getByLabel('Video (MP4)').setInputFiles(path.join(__dirname, '../courses/demo/lesson.mp4'));
  await page.getByRole('button', { name: 'Save lesson' }).click();
  await expect(page.getByRole('status')).toHaveText('Saved.');
  await page.getByRole('link', { name: 'How networks work' }).click();
  await expect(page.getByRole('link', { name: 'Watch again' })).toBeVisible();
  await shot(page, 'edit-course');
});

test('pages fit a phone', async ({ page }) => {
  await page.setViewportSize({ width: 390, height: 844 });
  await signIn(page, 'teacher');
  for (const url of ['/', '/courses/1/', '/lessons/2/', '/teach/', '/teach/courses/1/', '/teach/lessons/3/']) {
    await page.goto(url);
    expect(await page.evaluate(() => document.documentElement.scrollWidth - innerWidth), url).toBeLessThanOrEqual(0);
  }
});
