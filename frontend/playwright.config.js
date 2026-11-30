import { defineConfig, devices } from '@playwright/test'
import { mkdirSync, rmSync, writeFileSync } from 'node:fs'
import { tmpdir } from 'node:os'
import { join } from 'node:path'
import { fileURLToPath } from 'node:url'

const scratch = join(tmpdir(), `sunosignal-microphone-${process.pid}`)
mkdirSync(scratch, { recursive: true })
process.on('exit', () => rmSync(scratch, { recursive: true, force: true }))
const audio = join(scratch, 'speech.wav')
const rate = 48000
const frames = rate * 4
const wav = Buffer.alloc(44 + frames * 2)
wav.write('RIFF', 0)
wav.writeUInt32LE(wav.length - 8, 4)
wav.write('WAVEfmt ', 8)
wav.writeUInt32LE(16, 16)
wav.writeUInt16LE(1, 20)
wav.writeUInt16LE(1, 22)
wav.writeUInt32LE(rate, 24)
wav.writeUInt32LE(rate * 2, 28)
wav.writeUInt16LE(2, 32)
wav.writeUInt16LE(16, 34)
wav.write('data', 36)
wav.writeUInt32LE(frames * 2, 40)
for (let i = 0; i < frames; i++) {
  const t = i / rate
  const voice = Math.sin(2 * Math.PI * (380 * t + 25 * Math.sin(t * 5)))
  const envelope = 0.55 + 0.4 * Math.sin(2 * Math.PI * 4 * t)
  wav.writeInt16LE(Math.round(14000 * voice * envelope), 44 + i * 2)
}
writeFileSync(audio, wav)

const baseURL = 'http://127.0.0.1:8765'
export default defineConfig({
  testDir: './tests',
  workers: 1,
  timeout: 35000,
  reporter: 'list',
  use: {
    baseURL, permissions: ['microphone'],
    launchOptions: {
      executablePath: process.env.CHROMIUM_EXECUTABLE || undefined,
      args: ['--use-fake-device-for-media-stream', '--use-fake-ui-for-media-stream',
        `--use-file-for-fake-audio-capture=${audio}`],
    },
  },
  projects: [
    { name: 'desktop', use: { ...devices['Desktop Chrome'], viewport: { width: 1440, height: 900 } } },
    { name: 'Pixel 7', use: { ...devices['Pixel 7'] } },
  ],
  webServer: {
    command: '"${SUNOSIGNAL_PYTHON:-python}" -m tests.browser_server',
    cwd: fileURLToPath(new URL('../backend', import.meta.url)),
    url: `${baseURL}/api/health`,
    timeout: 15000,
  },
})
