import { expect, test } from '@playwright/test'

const danger = 'யாராவது உடனடி ஆபத்தில் இருக்கிறார்களா?'
const landmark = 'அரசுப் பள்ளி சந்திப்பில்தான் சம்பவம் நடந்ததா?'

async function setup(page, request, scenario) {
  expect((await request.post('/__test/setup', { data: { scenario } })).ok()).toBeTruthy()
  await page.route('https://tile.openstreetmap.org/**', route => route.abort())
  await page.goto('/')
  await expect(page.getByRole('heading', { name: 'We are listening.' })).toBeVisible()
}

async function consent(page) {
  await page.getByRole('checkbox', { name: /I agree/ }).check()
}

async function record(page) {
  await page.getByRole('button', { name: 'Start recording' }).click()
  const stop = page.getByRole('button', { name: 'Stop recording' })
  await expect(stop).toBeVisible()
  await expect(page.getByText(/Recording · [1-9]s/)).toBeVisible()
  await stop.click()
}

test('voice recording advances and retains Tamil after a short English answer', async ({ page, request }) => {
  await page.addInitScript(() => {
    window.exerciseStreams = []
    const get = navigator.mediaDevices.getUserMedia.bind(navigator.mediaDevices)
    navigator.mediaDevices.getUserMedia = async settings => {
      const stream = await get(settings)
      window.exerciseStreams.push(stream)
      return stream
    }
  })
  await setup(page, request, 'success')
  await expect(page.getByRole('textbox')).toHaveCount(0)
  await expect(page.getByRole('combobox')).toHaveCount(0)
  await expect(page.getByRole('button', { name: 'Start recording' })).toBeDisabled()
  await consent(page)
  const firstSpeech = page.waitForResponse(response => response.url().endsWith('/speech/1'))
  await record(page)
  await expect(page.locator('.latest').filter({ hasText: danger })).toBeVisible()
  expect((await firstSpeech).ok()).toBeTruthy()
  expect(await page.evaluate(() => window.exerciseStreams.every(s => s.getTracks().every(t => t.readyState === 'ended')))).toBeTruthy()
  const reply = page.waitForResponse(response => response.url().endsWith('/speech/3'))
  await record(page)
  await expect(page.locator('.latest').filter({ hasText: landmark })).toBeVisible()
  expect((await reply).ok()).toBeTruthy()
  const seen = await (await request.get('/__test/stats')).json()
  expect(seen.recognition).toHaveLength(2)
  for (const audio of seen.recognition) {
    expect(audio).toMatchObject({ channels: 1, rate: 16000, bits: 16, language_hint: false })
    expect(audio.seconds).toBeGreaterThan(0.7)
  }
  expect(seen.interpretation[1]).toBe('yes')
  expect(seen.speech).toEqual([danger, landmark])
  expect(await page.evaluate(() => document.documentElement.scrollWidth)).toBe(await page.evaluate(() => innerWidth))
})

test('retry survives reload and a playback failure preserves the accepted turn', async ({ page, request }) => {
  await setup(page, request, 'retry')
  await consent(page)
  const initial = page.waitForResponse(response => response.url().includes('/turns/'))
  await record(page)
  const failed = await initial
  expect(failed.status()).toBe(502)
  await expect(page.getByText('Synthetic interpretation failure')).toBeVisible()
  await page.reload()
  await expect(page.getByText(/Saved transcript/)).toBeVisible()
  await consent(page)
  const retry = page.waitForRequest(req => req.url() === failed.url())
  await page.getByRole('button', { name: 'Retry saved recording' }).click()
  expect((await retry).postData()).toBeNull()
  await expect(page.locator('.latest').filter({ hasText: danger })).toBeVisible()
  await expect(page.getByText(/Playback failed/)).toBeVisible()
  await page.reload()
  await expect(page.locator('.latest').filter({ hasText: danger })).toBeVisible()
  const seen = await (await request.get('/__test/stats')).json()
  expect(seen.recognition).toHaveLength(1)
  expect(seen.interpretation).toHaveLength(2)
  expect(seen.speech).toHaveLength(1)
  await page.getByRole('link', { name: 'Control room' }).click()
  await expect(page.getByRole('button', { name: /Caller confirmation pending/ })).toHaveCount(1)
})

test('control room links accounts, stores a team and recalculates hospital routes', async ({ page, request }) => {
  await setup(page, request, 'success')
  await page.getByRole('link', { name: 'Control room' }).click()
  await expect(page.getByRole('heading', { name: 'Evidence graph' })).toBeVisible()
  await expect(page.getByText('2 of 2 routes affected')).toBeVisible()
  await page.getByRole('button', { name: 'Confirm link' }).click()
  await expect(page.getByText('Link confirmed')).toBeVisible()
  await page.getByRole('searchbox', { name: 'Search reports' }).fill('SS-103')
  await page.getByRole('button', { name: /SS-103/ }).click()
  const detail = page.getByRole('region', { name: 'Incident detail' })
  await expect(detail.getByText('Market Road is blocked. Two people are injured.')).toBeVisible()
  await detail.getByRole('combobox', { name: 'Simulated team' }).selectOption('Demo South Team')
  await detail.getByRole('button', { name: 'Assign', exact: true }).click()
  await expect(detail.locator('.tags').getByText('Demo South Team', { exact: true })).toBeVisible()
  await page.getByText('Record exercise road condition').click()
  await page.getByRole('textbox', { name: 'Required note' }).fill('School Road exercise check.')
  await page.getByRole('button', { name: 'Save road condition' }).click()
  await expect(page.getByText('1 of 2 routes affected')).toBeVisible()
  await expect(page.getByText(/SS-104 \(uncertain\)/)).toBeVisible()
  await page.reload()
  await expect(page.getByText('1 of 2 routes affected')).toBeVisible()
  await expect(page.getByText('Link confirmed')).toBeVisible()
  expect(await page.evaluate(() => document.documentElement.scrollWidth)).toBe(await page.evaluate(() => innerWidth))
})
