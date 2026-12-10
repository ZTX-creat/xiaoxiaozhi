// 用 CDP 量一下页面里到底哪个元素撑宽了（Node 22+ 自带 WebSocket）
const DEBUG_PORT = process.env.CDP_PORT || '9222'
const listUrl = `http://127.0.0.1:${DEBUG_PORT}/json/list`

const targets = await (await fetch(listUrl)).json()
const page = targets.find((t) => t.type === 'page' && t.url.includes('8080'))
if (!page) {
  console.error('没找到目标页面', targets.map((t) => t.url))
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

await send('Runtime.enable')
await new Promise((resolve) => setTimeout(resolve, 2500))

const expression = `(() => {
  const pick = (sel) => {
    const el = document.querySelector(sel)
    if (!el) return null
    const rect = el.getBoundingClientRect()
    const style = getComputedStyle(el)
    return { w: Math.round(rect.width), left: Math.round(rect.left), right: Math.round(rect.right),
             padding: style.padding, display: style.display, overflowX: style.overflowX }
  }
  const offenders = []
  document.querySelectorAll('body *').forEach((el) => {
    const rect = el.getBoundingClientRect()
    if (rect.right > window.innerWidth + 1 && rect.width > 20) {
      offenders.push({ tag: el.tagName, cls: el.className?.toString().slice(0, 40), right: Math.round(rect.right), width: Math.round(rect.width) })
    }
  })
  return JSON.stringify({
    innerWidth: window.innerWidth,
    scrollWidth: document.documentElement.scrollWidth,
    bodyScrollWidth: document.body.scrollWidth,
    topbar: pick('.topbar-inner'),
    nav: pick('.nav'),
    userBox: pick('.user-box'),
    messages: pick('.messages'),
    msg: pick('.msg-assistant'),
    bubble: pick('.msg-assistant .bubble'),
    offenders: offenders.slice(0, 12),
  }, null, 1)
})()`

const result = await send('Runtime.evaluate', { expression, returnByValue: true })
console.log(result.result?.result?.value ?? JSON.stringify(result))
ws.close()
