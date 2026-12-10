// 通过 CDP 做设备模拟截图：node capture.mjs <url> <out.png> <width> <height>
const [, , url = 'http://127.0.0.1:8080/', out = 'shot.png', width = '390', height = '844', evalScript = ''] = process.argv
const fs = await import('node:fs/promises')

const targets = await (await fetch(`http://127.0.0.1:${process.env.CDP_PORT || '9222'}/json/list`)).json()
const page = targets.find((t) => t.type === 'page')
if (!page) {
  console.error('没有可用的页面目标')
  process.exit(1)
}

const ws = new WebSocket(page.webSocketDebuggerUrl)
let nextId = 1
const pending = new Map()
ws.addEventListener('message', (event) => {
  const message = JSON.parse(event.data)
  if (message.id && pending.has(message.id)) {
    pending.get(message.id)(message)
    pending.delete(message.id)
  }
})
await new Promise((resolve) => ws.addEventListener('open', resolve))

function send(method, params = {}) {
  const id = nextId++
  ws.send(JSON.stringify({ id, method, params }))
  return new Promise((resolve) => pending.set(id, resolve))
}

await send('Page.enable')
await send('Runtime.enable')
await send('Emulation.setDeviceMetricsOverride', {
  width: Number(width),
  height: Number(height),
  deviceScaleFactor: 2,
  mobile: true,
})
await send('Page.navigate', { url })
await new Promise((resolve) => setTimeout(resolve, 4000))

if (evalScript) {
  const evaluated = await send('Runtime.evaluate', { expression: evalScript, awaitPromise: true })
  console.log('eval:', JSON.stringify(evaluated.result?.result?.value ?? evaluated.result?.exceptionDetails?.text ?? 'ok'))
  await new Promise((resolve) => setTimeout(resolve, 1500))
}

const metrics = await send('Runtime.evaluate', {
  expression: 'JSON.stringify({innerWidth, innerHeight, scrollWidth: document.documentElement.scrollWidth})',
  returnByValue: true,
})
console.log('metrics:', metrics.result?.result?.value)

const shot = await send('Page.captureScreenshot', { format: 'png', captureBeyondViewport: false })
await fs.writeFile(out, Buffer.from(shot.result.data, 'base64'))
console.log('saved:', out)
ws.close()
