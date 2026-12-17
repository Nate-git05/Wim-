const screen = document.querySelector('#screen')
const brand = document.querySelector('#brand')
const footer = document.querySelector('#footer')
const storageKey = 'wim.auth.mockup'
const stages = ['login', 'signup', 'verify', 'identity', 'policies', 'ready']
const titles = {
  login: 'Sign in', signup: 'Create an account', verify: 'Verify your email',
  identity: 'Choose a username', policies: 'AgentMail policies', ready: 'Signed in'
}
const examples = {
  accepting_prompt: 'Prioritize direct personal and work requests, deadlines, and replies about delegated plans. Ignore spam, newsletters, and unsolicited promotions.',
  responding_prompt: 'Be calm, concise, and friendly. Handle routine follow-ups independently. Ask me before making commitments, spending money, or disclosing private information.'
}

function readSession() {
  try { return JSON.parse(sessionStorage.getItem(storageKey)) || {} }
  catch { return {} }
}

let session = readSession()
let renderVersion = 0

function saveSession(next) {
  session = next
  if (Object.keys(next).length) sessionStorage.setItem(storageKey, JSON.stringify(next))
  else sessionStorage.removeItem(storageKey)
}

async function api(path, method = 'GET', {body, token} = {}) {
  const headers = {Accept: 'application/json'}
  if (token) headers.Authorization = `Bearer ${token}`
  if (body !== undefined) headers['Content-Type'] = 'application/json'
  const response = await fetch(path, {
    method, headers, body: body === undefined ? undefined : JSON.stringify(body),
    cache: 'no-store', redirect: 'error'
  })
  const result = await response.json().catch(() => null)
  if (!response.ok) {
    const detail = result?.detail
    const message = Array.isArray(detail) ? detail.map(item => item.msg).join('\n') : detail
    throw new Error(typeof message === 'string' ? message : `Request failed (${response.status}).`)
  }
  return result
}

function navigate(stage) {
  if (location.hash === `#${stage}`) render()
  else location.hash = stage
}

function activeStage() {
  const requested = location.hash.slice(1)
  if (!stages.includes(requested)) return session.stage || 'login'
  if (requested === 'login' || requested === 'signup') return session.token ? session.stage : requested
  if (requested === 'verify') return session.pending ? 'verify' : (session.stage || 'login')
  return session.token ? session.stage : 'login'
}

function showMessage(message, success = false) {
  const feedback = screen.querySelector('.feedback')
  feedback.textContent = message
  feedback.toggleAttribute('data-success', success)
}

function screenHeader(stage) {
  const start = stage === 'login' || stage === 'signup'
  brand.className = start ? 'masthead' : 'onboarding'
  brand.replaceChildren()
  if (stage === 'verify') {
    const back = document.createElement('a')
    back.href = session.intent === 'signup' ? '#signup' : '#login'
    back.textContent = '←'
    back.className = 'back'
    back.setAttribute('aria-label', 'Change email address')
    brand.append(back)
  }
  const logo = document.createElement('a')
  logo.href = start ? '#login' : `#${stage}`
  logo.className = 'wordmark'
  logo.textContent = 'wim.'
  brand.append(logo)
  const tagline = document.createElement('p')
  tagline.className = start ? 'tagline' : 'tagline desktop-only'
  tagline.textContent = 'Your world, represented.'
  brand.append(tagline)
}

function drawGraph(canvas) {
  const ctx = canvas.getContext('2d')
  if (!ctx) return
  const nodes = [[17, 48], [52, 108], [126, 52], [208, 97], [295, 34], [337, 112], [409, 17], [261, 134]]
  const edges = [[0, 1], [1, 2], [1, 3], [2, 3], [2, 4], [3, 4], [3, 5], [3, 7], [4, 5], [4, 6]]
  ctx.strokeStyle = '#B2C4B3'
  ctx.lineWidth = 1.3
  for (const [from, to] of edges) {
    ctx.beginPath()
    ctx.moveTo(...nodes[from])
    ctx.lineTo(...nodes[to])
    ctx.stroke()
  }
  nodes.forEach(([x, y], index) => {
    const main = index === 3
    for (const [radius, color] of [[main ? 23 : 12, '#E2E9DF'], [main ? 16 : 6, main ? '#304D3C' : '#A2B3A0']]) {
      ctx.beginPath()
      ctx.arc(x, y, radius, 0, Math.PI * 2)
      ctx.fillStyle = color
      ctx.fill()
    }
  })
}

function screenFooter(stage) {
  footer.replaceChildren()
  const content = {
    login: ['Stay connected. Without the noise.', 'A more intentional way to communicate.'],
    signup: ['Stay connected. Without the noise.', 'A more intentional way to communicate.'],
    verify: ['Your identity matters.', 'Verification helps protect your account.'],
    identity: ['Your identity. Your network.', 'Every connection starts somewhere.']
  }[stage]
  if (!content) return
  if (stage !== 'verify') {
    const canvas = document.createElement('canvas')
    canvas.width = 426
    canvas.height = 150
    canvas.className = 'graph'
    canvas.setAttribute('aria-hidden', 'true')
    footer.append(canvas)
    drawGraph(canvas)
  }
  const heading = document.createElement('p')
  heading.className = 'footer-title'
  heading.textContent = content[0]
  const description = document.createElement('p')
  description.textContent = content[1]
  footer.append(heading, description)
}

async function submit(stage, body) {
  if (stage === 'login' || stage === 'signup') {
    const result = await api(`/auth/${stage}`, 'POST', {body})
    saveSession({intent: stage, stage: 'verify', pending: result.exp_token,
      email: body.email, name: [body.first_name, body.last_name].filter(Boolean).join(' ')})
  } else if (stage === 'verify') {
    const result = await api('/auth/verify', 'POST', {body, token: session.pending})
    saveSession({token: result.token, name: session.name, stage: session.intent === 'signup' ? 'identity' : 'ready'})
  } else if (stage === 'identity') {
    await api('/auth/setup', 'POST', {body, token: session.token})
    saveSession({...session, stage: 'policies'})
  } else {
    if (!body.accepting_prompt.trim() || !body.responding_prompt.trim()) throw new Error('Enter both policy preferences.')
    await api('/auth/setup/policies', 'PUT', {body, token: session.token})
    saveSession({...session, stage: 'ready'})
  }
  navigate(session.stage)
}

function bindForm(stage) {
  const form = screen.querySelector('form')
  if (!form) return
  const primary = form.querySelector('.primary')
  const update = () => {
    primary.disabled = !form.checkValidity()
    if (stage === 'verify') {
      const value = form.elements.user_code.value
      screen.querySelectorAll('.digits span').forEach((digit, index) => {
        digit.textContent = value[index] || '–'
        digit.toggleAttribute('data-current', index === value.length)
      })
    } else if (stage === 'identity') {
      screen.querySelector('#username-preview').textContent = `@${form.elements.username.value || 'yourusername'}`
    }
  }
  form.addEventListener('input', update)
  if (!['login', 'signup'].includes(stage)) update()
  form.addEventListener('submit', async event => {
    event.preventDefault()
    const version = renderVersion
    primary.disabled = true
    showMessage('')
    try { await submit(stage, Object.fromEntries(new FormData(form))) }
    catch (error) {
      if (version === renderVersion) showMessage(error.message)
    } finally {
      if (version === renderVersion) update()
    }
  })
}

function render() {
  const stage = activeStage()
  if (stage === 'ready') {
    const mcpRequest = new URLSearchParams(location.search).get('mcp_request')
    if (mcpRequest && /^[A-Za-z0-9_-]{43}$/.test(mcpRequest)) {
      location.replace('/mcp/consent?request_id=' + encodeURIComponent(mcpRequest))
      return
    }
    location.replace('./workspace.html#home')
    return
  }
  const version = ++renderVersion
  if (location.hash !== `#${stage}`) history.replaceState(null, '', `#${stage}`)
  document.title = `${titles[stage]} · Wim`
  document.body.dataset.stage = stage
  screenHeader(stage)
  screen.replaceChildren(document.getElementById(stage).content.cloneNode(true))
  screenFooter(stage)
  bindForm(stage)

  if (stage === 'verify') {
    screen.querySelector('#verification-email').textContent = session.email
    screen.querySelector('#change-email').href = session.intent === 'signup' ? '#signup' : '#login'
    const resend = screen.querySelector('#resend')
    resend.onclick = async () => {
      resend.disabled = true
      try {
        const result = await api('/auth/code', 'PATCH', {token: session.pending})
        if (version === renderVersion) showMessage(result.response, true)
      } catch (error) {
        if (version === renderVersion) showMessage(error.message)
      } finally { resend.disabled = false }
    }
  } else if (stage === 'identity') {
    screen.querySelector('#display-name').textContent = session.name || 'Your profile'
    screen.querySelector('#initials').textContent = (session.name || 'Wim').split(/\s+/).map(word => word[0]).slice(0, 2).join('').toUpperCase()
  } else if (stage === 'policies') {
    api('/profile/', 'GET', {token: session.token}).then(data => {
      if (version === renderVersion) screen.querySelector('#agent-address').textContent = data.agent_info.agent_address
    }).catch(error => {
      if (version === renderVersion) {
        screen.querySelector('#agent-address').textContent = 'Could not load the inbox address.'
        showMessage(error.message)
      }
    })
    for (const button of screen.querySelectorAll('[data-example]')) {
      button.onclick = () => {
        const field = screen.querySelector(`[name="${button.dataset.example}"]`)
        field.value = examples[button.dataset.example]
        field.dispatchEvent(new Event('input', {bubbles: true}))
        field.focus()
      }
    }
  }
}

window.addEventListener('hashchange', render)
render()
