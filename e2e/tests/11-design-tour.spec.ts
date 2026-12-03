import { expect, test, type Browser, type Page } from '@playwright/test';

import { bringOnScreen, button, openApp, scrollTo, seen, snap, stateFile, tab } from '../helpers/flutter';

/**
 * A picture tour of the 21 Nov 2026 redesign (Ink & Rose colours, the kurta logo, 3D garments
 * turning 360°, the new navbar, product cards and the fit guide) in light and dark, saved to
 * e2e/screens/tour-*.png for a person to judge. It also checks the new parts work: the landing
 * page's garment chips, the fit guide's tops/jeans switch and its sheet of pieces in your size.
 * Needs no Gemini and no GPU.
 */
const VIEW = { width: 412, height: 915 };

/** The app keeps its own theme setting (Profile > Appearance, default light), not the browser's. */
async function useTheme(page: Page, scheme: 'light' | 'dark') {
  await page.addInitScript((mode) => localStorage.setItem('flutter.theme_mode', JSON.stringify(mode)), scheme);
}

async function signedOut(browser: Browser, scheme: 'light' | 'dark'): Promise<Page> {
  const page = await browser.newPage({ viewport: VIEW, colorScheme: scheme });
  await useTheme(page, scheme);
  await openApp(page);
  await expect(button(page, 'Log in')).toBeVisible({ timeout: 90_000 });
  return page;
}

async function signedIn(browser: Browser, scheme: 'light' | 'dark'): Promise<Page> {
  const page = await browser.newPage({ viewport: VIEW, colorScheme: scheme, storageState: stateFile('WOMAN') });
  await useTheme(page, scheme);
  await openApp(page);
  await page.waitForURL(/#\/home/, { timeout: 90_000 });
  await page.waitForTimeout(2500); // the cards come in and the garments start turning
  return page;
}

for (const scheme of ['light', 'dark'] as const) {
  test(`landing page with the 3D showcase (${scheme})`, async ({ browser }) => {
    const page = await signedOut(browser, scheme);
    await page.waitForTimeout(2500);
    await snap(page, `tour-landing-${scheme}`);
    // the chips switch the garment on the stage
    const kurta = page.getByRole('button', { name: 'Kurta', exact: true }).or(page.getByRole('checkbox', { name: 'Kurta' })).first();
    await kurta.click();
    await page.waitForTimeout(1500);
    await snap(page, `tour-landing-kurta-${scheme}`);
    await scrollTo(page, seen(page, 'Chat with Zayn'));
    await bringOnScreen(page, seen(page, 'Chat with Zayn'));
    await snap(page, `tour-landing-features-${scheme}`);
    await page.close();
  });

  test(`home: studio cards, product cards, fit guide and navbar (${scheme})`, async ({ browser }) => {
    const page = await signedIn(browser, scheme);
    await expect(seen(page, /Virtual\s+Try-On/)).toBeVisible();
    await snap(page, `tour-home-${scheme}`);

    await scrollTo(page, seen(page, 'Trending for you'), 30);
    const tryOn = page.getByRole('button', { name: /^Try on$/ }).first();
    await scrollTo(page, tryOn);
    await bringOnScreen(page, tryOn);
    await page.waitForTimeout(1200);
    await snap(page, `tour-products-${scheme}`);

    const guide = seen(page, 'How each cut sits');
    await scrollTo(page, guide, 30);
    await bringOnScreen(page, guide);
    await page.waitForTimeout(800);
    await snap(page, `tour-fit-guide-${scheme}`);
    await page.getByRole('button', { name: 'Jeans' }).or(page.getByRole('radio', { name: 'Jeans' })).first().click();
    await page.waitForTimeout(800);
    await snap(page, `tour-fit-guide-jeans-${scheme}`);
    if (scheme === 'light') {
      await page.getByRole('button', { name: /^Wide leg fit:/ }).first().click();
      await expect(seen(page, 'Wide leg fit')).toBeVisible();
      await expect(seen(page, /jeans in your size|Nothing in this cut|in your size right now/)).toBeVisible({ timeout: 90_000 });
      await page.waitForTimeout(1500);
      await snap(page, 'tour-fit-sheet-light');
      await page.mouse.click(206, 40); // above the sheet: closes it
      await page.waitForTimeout(600);
    }
    await page.close();
  });

  test(`every tab in the new look (${scheme})`, async ({ browser }) => {
    const page = await signedIn(browser, scheme);
    for (const [label, url, name] of [
      ['Try-On', /#\/try-on/, 'tryon'],
      ['Hair', /#\/hairstyle/, 'hair'],
      ['Stylist', /#\/chat/, 'stylist'],
      ['Saved', /#\/wardrobe/, 'saved'],
      ['Profile', /#\/profile/, 'profile'],
    ] as const) {
      await tab(page, label);
      await page.waitForURL(url, { timeout: 30_000 });
      await page.waitForTimeout(1500);
      await snap(page, `tour-${name}-${scheme}`);
    }
    await page.close();
  });
}
