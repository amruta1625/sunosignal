import { mkdir } from 'node:fs/promises'
import { resolve } from 'node:path'
import { chromium, devices } from '@playwright/test'

const [url, destination] = process.argv.slice(2)
if (!url || !destination) {
  process.stderr.write('Usage: npm run capture -- http://127.0.0.1:8000 /path/to/fresh-previews\n')
  process.exit(1)
}

const output = resolve(destination)
await mkdir(output, { recursive: true })
const browser = await chromium.launch({ executablePath: process.env.CHROMIUM_EXECUTABLE || undefined })
try {
  for (const [name, device] of Object.entries({
    desktop: { viewport: { width: 1440, height: 900 } },
    'pixel-7': devices['Pixel 7'],
  })) {
    const context = await browser.newContext(device)
    const page = await context.newPage()
    await page.goto(url)
    await page.getByRole('heading', { name: 'We are listening.' }).waitFor()
    await page.screenshot({ path: resolve(output, `fresh-community-${name}.png`), fullPage: true })
    await page.getByRole('link', { name: 'Control room' }).click()
    await page.getByRole('heading', { name: 'Evidence graph' }).waitFor()
    await page.screenshot({ path: resolve(output, `fresh-control-room-${name}.png`), fullPage: true })
    await context.close()
  }
} finally {
  await browser.close()
}
