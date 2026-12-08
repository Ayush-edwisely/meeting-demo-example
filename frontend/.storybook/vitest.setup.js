import { afterEach, expect } from 'vitest';
import { page } from 'vitest/browser';

// Visual regression: after each story test passes, compare the rendered page with its committed
// reference in src/__screenshots__/. Each viewport is its own story, so this is a snapshot per story
// per viewport. Update references on purpose with: npx vitest run --project=storybook --update
// ponytail: references are made on macOS + Chromium; regenerate them when CI moves to Linux runners.
afterEach(async ({ task }) => {
  if (task.result?.state === 'fail') return;
  await expect.element(page.elementLocator(document.body)).toMatchScreenshot();
});
