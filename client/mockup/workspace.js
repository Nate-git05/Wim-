const page = document.querySelector('#page')
const sessionKey = 'wim.auth.mockup'
const session = JSON.parse(sessionStorage.getItem(sessionKey) || '{}')
const titles = {home: 'Home', tickets: 'Tickets', objectives: 'Objectives', network: 'Network', profile: 'Profile', inbox: 'Inbox'}
let renderVersion = 0
let noticeTimeout
let lastPendingCount
let refreshingInbox = false

if (!session.token || session.stage !== 'ready') location.replace('./')
else {
  window.addEventListener('hashchange', render)
  render()
  loadAccount()
  window.setInterval(refreshInboxBadge, 15000)
  document.addEventListener('visibilitychange', refreshInboxBadge)
}

function html(value) {
  return String(value ?? '').replace(/[&<>"']/g, char => ({
    '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;'
  }[char]))
}

function formatDate(value) {
  if (!value) return ''
  const date = new Date(value)
  return Number.isNaN(date.getTime()) ? value : new Intl.DateTimeFormat('en-US', {
    month: 'short', day: 'numeric', year: 'numeric'
  }).format(date)
}

function flash(message) {
  const notice = document.querySelector('#notice')
  notice.textContent = message
  clearTimeout(noticeTimeout)
  noticeTimeout = setTimeout(() => { notice.textContent = '' }, 6000)
}

async function api(path, method = 'GET', body) {
  const headers = {Accept: 'application/json', Authorization: `Bearer ${session.token}`}
  if (body !== undefined) headers['Content-Type'] = 'application/json'
  const response = await fetch(path, {
    method, headers, cache: 'no-store',
    body: body === undefined ? undefined : JSON.stringify(body)
  })
  if (response.status === 401) {
    sessionStorage.removeItem(sessionKey)
    location.replace('./#login')
    throw new Error('Please sign in again.')
  }
  const result = await response.json().catch(() => null)
  if (!response.ok) {
    const detail = result?.detail
    throw new Error(Array.isArray(detail) ? detail.map(item => item.msg).join('\n') : detail || `Request failed (${response.status}).`)
  }
  return result
}

function list(value) { return Array.isArray(value) ? value : [] }
function href(...parts) { return '#' + parts.map(encodeURIComponent).join('/') }
function link(url, label, cls = '') { return `<a class="${cls}" href="${html(url)}">${html(label)}</a>` }
function back(url, label) { return link(url, `← ${label}`) }
function heading(title, subtitle = '') {
  return `<div><h1>${html(title)}</h1>${subtitle ? `<p class="intro">${html(subtitle)}</p>` : ''}</div>`
}
function card(content, cls = '') { return `<section class="card ${cls}">${content}</section>` }
function empty(message) { return card(`<p class="muted">${html(message)}</p>`) }
function banner(label, content) {
  return `<section class="banner"><p class="kicker">${html(label)}</p>${content}</section>`
}
function metrics(...stats) {
  return `<div class="metrics">${stats.map(([label, value]) =>
    `<div class="metric"><strong>${html(String(value).padStart(2, '0'))}</strong><span>${html(label)}</span></div>`).join('')}</div>`
}
function pill(value, warning = false) { return `<span class="pill${warning ? ' warning' : ''}">${html(value)}</span>` }
function avatar(text) {
  return `<span class="avatar" aria-hidden="true">${html(String(text || 'W').charAt(0).toUpperCase())}</span>`
}
function itemTitle(name, subtitle, url) {
  return `<div class="row">${avatar(name)}<div><h3>${url ? link(url,name) : html(name)}</h3>${subtitle ? `<p class="muted">${html(subtitle)}</p>` : ''}</div>${url ? link(url, '›') : ''}</div>`
}
function search(label, value = '', remote = false) {
  return `<input type="search" id="search" aria-label="${html(label)}" placeholder="${html(label)}" value="${html(value)}"${remote ? ' data-remote' : ''}>`
}
function queryLink(parts, values) {
  const params = new URLSearchParams(Object.entries(values).filter(([, value]) => value != null && value !== ''))
  return href(...parts) + (params.size ? `?${params}` : '')
}
function tabs(items, selected) {
  return `<div class="tabs">${items.map(([value, label, url]) =>
    `<a class="button" href="${html(url)}"${value === selected ? ' aria-current="page"' : ''}>${html(label)}</a>`).join('')}</div>`
}
function offsetPager(parts, params, next) {
  const current = Number(params.offset || 0)
  const size = next != null ? next - current : (Number(params.size) || 12)
  return `<div class="actions">${current ? link(queryLink(parts, {...params, offset: Math.max(0,current-size)}), '← Previous', 'button') : ''}
    ${next != null ? link(queryLink(parts, {...params, size, offset:next}), 'Next →', 'button') : ''}</div>`
}
function cursorPager(parts, params, data, count) {
  const filter = {status:params.status}
  const prev = ((params.cursor || params.precursor) && data.precursor)
    ? queryLink(parts, {...filter, precursor:data.precursor}) : null
  const next = count >= 4 && data.cursor ? queryLink(parts, {...filter, cursor:data.cursor}) : null
  return `<div class="actions">${prev ? link(prev,'← Newer','button') : ''}${next ? link(next,'Older →','button') : ''}</div>`
}
function searchable(content, terms) {
  return `<div data-search-text="${html(terms.filter(Boolean).join(' ').toLowerCase())}">${content}</div>`
}

async function loadAccount() {
  try {
    const result = await api('/profile/')
    const user = result.user_info
    document.querySelector('#identity').textContent = user.full_name
    document.querySelector('#initials').textContent = user.full_name.split(/\s+/).slice(0,2).map(name => name[0]).join('')
  } catch { /* The current page displays its own loading error. */ }
}

function badge(count, notify = false) {
  const element = document.querySelector('#inbox-badge')
  element.textContent = count
  element.hidden = !count
  if (notify && lastPendingCount !== undefined && count > lastPendingCount) {
    flash('Wim needs your attention. Open the Inbox to review the new request.')
  }
  lastPendingCount = count
}

async function refreshInboxBadge() {
  if (document.hidden || refreshingInbox) return
  refreshingInbox = true
  try {
    const data = await api('/inbox/?limit=1')
    badge(data.pending_count, true)
  } catch {
    // Leave the current count visible and retry on the next refresh.
  } finally {
    refreshingInbox = false
  }
}

async function home() {
  const data = await api('/home/')
  const attention = data.latest_delegation
  const activity = list(data.latest_activitess)
  const representative = banner('Your representative', `<h2>${html(data.agent_mail_id)}</h2>
    <p class="muted">● ${html(data.agent_mail_state)}</p>
    <footer>${link(href('profile'), `${data.num_of_connected_accounts} connected email accounts →`)}</footer>`)
  const counts = `<div class="split">
    ${card(`<strong>${html(data.num_of_pending_tickets)}</strong>${link(href('tickets'), 'Pending tickets →')}`)}
    ${card(`<strong>${html(data.num_of_active_jobs)}</strong>${link(href('objectives'), 'Active delegations →')}`)}
  </div>`
  const request = typeof attention === 'object' && attention
    ? card(`${pill('Confirmation required',true)}<h3>${html(attention.question)}</h3>
      <p class="muted">${html(attention.summary)}</p>${link(href('inbox'), 'Review in Inbox →', 'button')}`)
    : empty(attention || 'Nothing needs your attention right now.')
  const updates = activity.length ? `<div class="stack">${activity.map(item => card(
    `${itemTitle(item.activity_name, item.created_at)}<p class="muted">${html(item.activity_description)}</p>`
  )).join('')}</div>` : empty('No recent activity.')
  const date = new Intl.DateTimeFormat('en-US', {weekday:'long', month:'long', day:'numeric'})
  return heading(`Hello, ${data.user_first_name}.`, date.format(new Date(data.current_date))) +
    `<div class="home-overview">
      <div class="home-summary stack">${representative}${counts}</div>
      <section class="home-attention stack"><h2>Needs your attention</h2>${request}</section>
    </div>
    <section class="home-activity stack"><h2>Activity</h2>${updates}</section>
    <div class="home-create">${link(href('objectives','create'), '+ Create objective', 'button primary full')}</div>`
}

async function tickets(parts, params) {
  if (parts[1]) {
    const id = encodeURIComponent(parts[1])
    const data = await api(`/tickets/${id}`)
    return back(href('tickets'),'Back to tickets') + heading(data.name, data.organization || data.sender.address) +
      `<div>${pill('Awaiting delegation', true)}</div>` +
      card(`<h2>Ticket information</h2><p class="muted">${html(data.summary)}</p><footer>
        ${itemTitle(data.sender.name || data.sender.address, data.sender.name ? data.sender.address : '')}
        <p class="muted">Received through ${html(data.recipients.map(contact => contact.address).join(', '))}</p></footer>`) +
      card(`<h2>Requested actions</h2>${data.requested_actions.length ? `<ul>${data.requested_actions.map(item => `<li>${html(item)}</li>`).join('')}</ul>` : '<p class="muted">No specific actions were identified.</p>'}`) +
      `<details class="card" id="original-email" data-key="${html(data.email_key)}"><summary>View original email</summary><div id="email-content"></div></details>` +
      card(`<h2>Delegate conversation</h2><form data-submit="delegate">
        <label>Delegation instructions<textarea name="instructions" rows="5" required placeholder="Tell Wim what to accomplish and how to handle the conversation…"></textarea></label>
        <label>Required check-ins (optional, one per line)<textarea name="check_ins" rows="2"></textarea></label>
        <button type="button" data-action="example-ticket">Use example instructions</button>
        <button class="primary">Delegate conversation →</button></form>`) +
      '<div class="actions"><button class="danger" data-action="decline-ticket">Dismiss ticket</button></div>'
  }
  const pointer = new URLSearchParams(params)
  const data = await api(`/tickets/?${pointer}`)
  const items = list(data.cached_tickets)
  return heading('Tickets', 'Review incoming conversations and decide what to delegate.') +
    banner('Pending tickets', metrics(['Conversations awaiting delegation',data.num_cached_tickets])) +
    search('Search pending tickets…') + '<h2>Awaiting delegation</h2>' +
    (items.length ? `<div class="stack">${items.map(item => searchable(card(
      `${itemTitle(item.name,item.sender,href('tickets',item.id))}<p class="muted">${html(item.description)}</p>`
    ), [item.name,item.sender,item.description])).join('')}</div>` : empty(typeof data.cached_tickets === 'string' ? data.cached_tickets : 'No pending tickets.')) +
    cursorPager(['tickets'],params,data,items.length)
}

async function objectives(parts, params) {
  if (parts[1] === 'create') {
    const profile = await api('/profile/')
    const addresses = [profile.agent_info.agent_address, ...list(profile.connected_emails)].filter(Boolean)
    return back(href('objectives'),'Back to objectives') + heading('Create objective', 'Give Wim a goal and choose the email address it should use.') +
      card(`<form data-submit="objective">
        <label>Name<input name="name" required></label>
        <label>Objective<textarea name="objective" rows="3" required></textarea></label>
        <label>Instructions<textarea name="instructions" rows="5" required></textarea></label>
        <label>Recipient email addresses<input name="contacts_emails_to" type="email" multiple required></label>
        <label>Communication channel<select name="communication_channel" required>${addresses.map(address => `<option>${html(address)}</option>`).join('')}</select></label>
        <label>Required confirmations (optional, one per line)<textarea name="required_confirmations" rows="3"></textarea></label>
        <p class="muted">Submitting an objective may send a real email.</p>
        <button class="primary">Create objective →</button></form>`)
  }
  if (parts[1]) {
    const data = await api(`/objectives/${encodeURIComponent(parts[1])}`)
    const active = data.status === 'ACTIVE'
    const latest = data.progress.at(-1)
    return back(href('objectives'),'Back to objectives') + heading(data.name,data.assigned_at ? `Assigned ${data.assigned_at}` : '') +
      banner('Objective status', `<h2>${html(statusName(data.status))}</h2>${latest ? `<footer><p class="kicker">Latest update</p><p>${html(latest.progress)}</p></footer>` : ''}`) +
      card(`<h2>Objective information</h2><p class="muted">${html(data.objective)}</p><footer>
        <p><strong>Contacts</strong> · ${html(data.conversation_channel.join(', '))}</p>
        <p><strong>Communicating through</strong> · ${html(data.communication_channel)}</p></footer>`) +
      `<details class="card" open><summary>Delegation instructions</summary><p class="muted pre">${html(data.instructions)}</p><footer>
        <h3>Required confirmations</h3>${data.required_confirmations.length ? `<ul>${data.required_confirmations.map(item=>`<li>${html(item)}</li>`).join('')}</ul>` : '<p class="muted">No additional confirmations specified.</p>'}</footer></details>` +
      '<h2>Objective activity</h2>' +
      (data.progress.length ? card(`<ol class="timeline">${data.progress.map(item => `<li><strong>${html(item.name)}</strong><p class="muted">${html(item.progress)}</p><small>${html(item.created_at)}</small></li>`).join('')}</ol>`) : empty('No progress has been recorded yet.')) +
      (data.conversation_thread_id ? card(link(href('network','threads',data.conversation_thread_id),'View associated conversation →')) : '') +
      (active ? '<h2>Manage objective</h2><div class="actions"><button data-action="hand-back" class="primary">Take over objective</button><button data-action="cancel" class="danger">Cancel objective</button></div>' : '')
  }
  const status = params.status || 'active'
  const data = await api(`/objectives/?${new URLSearchParams({...params,status})}`)
  const items = list(data.ongoing_objectives)
  return heading('Objectives', 'Manage the responsibilities you’ve assigned to your representative.') +
    banner('Your objectives', metrics(['Active',data.user_objectives.active],['Completed',data.user_objectives.completed])) +
    search('Search objectives…') +
    tabs(['active','completed','all'].map(option => [option,option[0].toUpperCase()+option.slice(1),queryLink(['objectives'],{status:option})]),status) +
    `<h2>${status === 'active' ? 'Ongoing objectives' : status === 'completed' ? 'Completed objectives' : 'All objectives'}</h2>` +
    (items.length ? `<div class="stack">${items.map(item => searchable(card(
      `${itemTitle(item.name, item.contact, href('objectives',item.id))}<p class="muted">${html(item.objective)}</p>${pill(statusName(item.status))}
        ${item.current_progress ? `<footer><p class="kicker muted">Latest update</p><p>${html(item.current_progress)}</p><p class="muted">${html(item.last_progress_time)}</p></footer>` : ''}`
    ),[item.name,item.contact,item.objective,item.current_progress])).join('')}</div>` :
      empty(status === 'completed' ? 'No completed objectives.' : 'No objectives on this page.')) +
    cursorPager(['objectives'],{...params,status},data,items.length) +
    link(href('objectives','create'), '+ Create objective', 'button primary full')
}

function statusName(status) {
  return {ACTIVE:'In progress',COMPLETED:'Completed',CANCELED:'Canceled',HANDED_BACK:'Handed back'}[status] || status
}

async function inbox(parts, params) {
  if (parts[1]) {
    const data = await api(`/inbox/${encodeURIComponent(parts[1])}`)
    let response = ''
    if (data.can_respond) {
      response = card(`<h2>Your response</h2><form data-submit="respond">
        <fieldset class="choices"><legend>Decision</legend><label><input type="radio" name="decision" value="approve"> Approve</label><label><input type="radio" name="decision" value="decline"> Decline</label><label><input type="radio" name="decision" value="instructions" checked> Provide instructions</label></fieldset>
        <label>Additional instructions<textarea name="instructions" rows="4"></textarea></label>
        <button class="primary">Send response →</button></form>`)
    } else if (data.status === 'pending') {
      response = empty('This request has no saved reply reference.')
    } else if (data.decision) {
      response = card(`<h2>Your response</h2><p>${html(data.decision)}</p><p class="pre">${html(data.response)}</p>`)
    } else if (data.unread) {
      response = '<div><button class="primary" data-action="mark-read">Mark as read</button></div>'
    }
    return back(href('inbox'),'Back to inbox') + heading(data.name, formatDate(data.created_at)) +
      `<div>${pill(data.status === 'pending' ? 'Awaiting your response' : 'Resolved', data.status === 'pending')}</div>` +
      card(`<h2>Your representative</h2><p class="pre">${html(data.description)}</p>
            ${data.question ? `<footer><strong>${html(data.question)}</strong></footer>` : ''}`) +
      (data.conversation_thread_id ? card(link(href('network','threads',data.conversation_thread_id),'View associated conversation →')) : '') + response
  }
  const status = params.status || 'pending'
  const data = await api(`/inbox/?${new URLSearchParams({status, offset:params.offset || 0})}`)
  badge(data.pending_count)
  return heading('Inbox','Review requests and updates from your representative.') +
    banner('Needs your attention',metrics(['Pending requests',data.pending_count],['Confirmations',data.confirmation_count])) +
    tabs(['pending','resolved','all'].map(value => [value,value[0].toUpperCase()+value.slice(1),queryLink(['inbox'],{status:value})]),status) +
    `<h2>${status === 'pending' ? 'Pending requests' : status === 'resolved' ? 'Resolved requests' : 'All inbox messages'}</h2>` +
    (data.items.length ? `<div class="stack">${data.items.map(item => card(
      `${itemTitle(item.name,formatDate(item.created_at),href('inbox',item.id))}${pill(item.type.replaceAll('_',' '),item.status==='pending')}
       <p class="muted">${html(item.description)}</p><footer>${link(href('inbox',item.id),'View request →')}</footer>`
    )).join('')}</div>` : empty('No messages in this view.')) + offsetPager(['inbox'],params,data.next_offset)
}

const networkTabs = {conversations:'Conversations',organizations:'Organizations',people:'People'}
async function network(parts, params) {
  const category = Object.hasOwn(networkTabs, parts[1]) ? parts[1] : 'conversations'
  if (parts[1] === 'threads' && parts[2]) {
    const data = await api(`/network/threads/${encodeURIComponent(parts[2])}?offset=${encodeURIComponent(params.offset || 0)}`)
    return back(href('network'),'Back to network') + heading('Conversation history','Messages are shown in chronological order.') +
      (data.exchanges.length ? `<div class="stack">${data.exchanges.map(exchange => card(
        `${itemTitle(exchange.subject || 'Email exchange',formatDate(exchange.created_at))}
        ${exchange.incoming_message ? `<div><h3>Incoming</h3><p class="pre">${html(messageText(exchange.incoming_message))}</p></div>` : ''}
        ${exchange.replying_message ? `<div><h3>Outgoing</h3><p class="pre">${html(exchange.replying_message)}</p></div>` : ''}`
      )).join('')}</div>` : empty('No saved messages for this conversation.')) +
      offsetPager(['network','threads',parts[2]],{...params,size:40},data.next_offset)
  }
  if (parts[2]) {
    const data = await api(`/network/${category}/${encodeURIComponent(parts[2])}`)
    return back(href('network',category),`Back to ${networkTabs[category].toLowerCase()}`) +
      heading(data.name, [data.address !== data.name && data.address,data.domain].filter(Boolean).join(' · ')) +
      (category === 'conversations' ? banner('Conversation overview', metrics(['Participants',data.participant_count],['Threads',data.thread_count])) : '') +
      (category === 'organizations' ? banner('Your connections', metrics(['Connected addresses',data.contact_count])) : '') +
      (data.description ? card(`<h2>About this conversation</h2><p class="muted">${html(data.description)}</p>`) : '') +
      (data.contacts.length ? '<h2>Communication addresses</h2>' +
        (category === 'organizations' ? search(`Search within ${data.name}…`) : '') +
        `<div class="stack">${data.contacts.map(contact => searchable(card(itemTitle(
          contact.name, contact.domain || contact.address, category === 'organizations' ? href('network','people',contact.id) : null
        )),[contact.name,contact.domain,contact.address])).join('')}</div>` : '') +
      (data.thread_ids.length ? '<h2>Conversation threads</h2>' +
        data.thread_ids.map((id,index) => card(link(href('network','threads',id),`View thread ${index+1} →`))).join('') : '') +
      (data.conversations.length ? '<h2>Associated conversations</h2>' + data.conversations.map(item =>
        card(itemTitle(item.name,item.description,href('network','conversations',item.id)))
      ).join('') : '')
  }
  const query = new URLSearchParams({tab:category,q:params.q || '',offset:params.offset || 0})
  const data = await api(`/network/?${query}`)
  return heading('Network','Discover the people, organizations, and conversations in your communication network.') +
    banner('Your network',metrics(...Object.entries(networkTabs).map(([key,label]) => [label,data.counts[key]]))) +
    search(`Search ${networkTabs[category].toLowerCase()}…`,params.q || '',true) +
    tabs(Object.entries(networkTabs).map(([key,label]) => [key,label,href('network',key)]),category) +
    `<h2>${html(networkTabs[category])}</h2>` +
    (data.items.length ? `<div class="stack">${data.items.map(item => card(
      `${itemTitle(item.name,item.domain || (item.address === item.name ? '' : item.address),href('network',category,item.id))}
       ${item.description ? `<p class="muted">${html(item.description)}</p>` : ''}
       ${category === 'conversations' ? `<footer>${html(item.participant_count)} participants · ${html(item.thread_count)} threads</footer>` :
          category === 'organizations' ? `<footer>${html(item.contact_count)} connected addresses</footer>` : ''}`
    )).join('')}</div>` : empty('No matching entries in your network.')) +
    offsetPager(['network',category],params,data.next_offset)
}

function messageText(value) {
  try {
    const message = JSON.parse(value)
    return typeof message.text === 'string' ? message.text : value
  } catch { return value }
}

async function profile(parts, params) {
  if (parts[1] === 'policies' && parts[2]) {
    const channel = (await api('/profile/channels')).find(item => item.id === parts[2])
    if (!channel) throw new Error('Communication channel not found.')
    return back(href('profile'),'Back to profile') +
      heading('Configure your policies.', 'Tell Wim what to pay attention to and how to communicate on your behalf.') +
      banner('Communication channel',`<h2>${html(channel.address)}</h2><p class="muted">${channel.provider === 'agentmail' ? 'Dedicated agent inbox' : 'Connected email'}</p>`) +
      `<form data-submit="policies" data-provider="${channel.provider}">
        ${card('<label>Accepting policy<textarea name="accepting_prompt" rows="6" required placeholder="What should Wim accept, prioritize, or ignore?"></textarea></label>')}
        ${card('<label>Responding policy<textarea name="responding_prompt" rows="6" required placeholder="How should Wim write, and when should it consult you?"></textarea></label>')}
        <div><button class="primary">Save policies →</button></div>
      </form>`
  }
  if (parts[1] === 'connect') {
    const calendar = await api('/profile/calendar')
    const option = calendar.configured && !calendar.connected
      ? '<label class="checkbox-option"><input type="checkbox" name="connect_calendar"> Also connect Google Calendar for scheduling</label><p class="muted">For an email address with a Google Calendar, Google will ask for Calendar access after you connect email.</p>'
      : ''
    return back(href('profile'),'Back to profile') + heading('Connect an email account') +
      card(`<form data-submit="connect"><label>Email address<input type="email" name="email" required></label>
        ${option}<button class="primary">Continue →</button></form>`)
  }
  const [data, channels, calendar] = await Promise.all([
    api('/profile/'), api('/profile/channels'), api('/profile/calendar')
  ])
  const calendarMessage = {
    connected: 'Google Calendar connected.',
    denied: 'Google Calendar authorization was canceled.',
    failed: 'Google Calendar could not be connected. Try again.',
    wrong_account: 'Google Calendar was not connected. Choose the same Google account you used for email.',
    unavailable: 'Email is connected. Calendar setup did not start. You can connect it below.'
  }[params.calendar]
  const calendarCard = card(`<h2>Google Calendar</h2>
    <p class="muted">${calendar.connected ? 'Wim can check availability and reserve times on your primary calendar.' :
      calendar.configured ? 'Connect your primary calendar so Wim can handle scheduling from AgentMail.' :
      'Calendar OAuth is not configured on this server.'}</p>
    ${calendarMessage ? `<p role="status">${html(calendarMessage)}</p>` : ''}
    ${calendar.connected ? '<button data-action="disconnect-calendar">Disconnect Calendar</button>' :
      `<button class="primary" data-action="connect-calendar"${calendar.configured ? '' : ' disabled'}>Connect Google Calendar</button>`}`)
  return heading('Profile','Manage your identity and how you’re represented.') +
    (params.email === 'connected' ? '<p class="notice" role="status">Email account connected.</p>' : '') +
    card(`${itemTitle(data.user_info.full_name,`@${data.user_info.username} · Member since ${data.user_info.member_since}`)}
      ${data.user_info.email ? `<footer><p class="kicker muted">Account email</p><p>${html(data.user_info.email)}</p></footer>` : ''}`) +
    banner('Your representative', `<h2>${html(data.agent_info.agent_address)}</h2><p class="muted">● ${html(data.agent_info.state)}</p>`) +
    calendarCard +
    '<h2>Communication channels</h2>' +
    channels.map((channel,index) => `<details class="card"${index === 0 ? ' open' : ''}><summary>${html(channel.address)} · ${channel.provider === 'agentmail' ? 'Dedicated agent inbox' : 'Connected email'}</summary>
      <div class="stack">${[['Accepting policy',channel.accepting_policy],['Responding policy',channel.responding_policy]].map(([label,policy]) => card(
        `<p class="kicker muted">${label}</p><h3>${html(policy?.name || 'Not configured')}</h3>${policy ? `<p class="muted">${html(policy.description)}</p>` : ''}`
      )).join('')}</div><footer>${link(href('profile','policies',channel.id),'Manage policies →')}</footer></details>`).join('') +
    link(href('profile','connect'),'+ Connect communication channel','button primary full') +
    '<div class="actions"><button class="danger" data-action="sign-out">Sign out</button></div>'
}

function locationState() {
  const [path, query] = location.hash.slice(1).split('?')
  const parts = path.split('/').map(decodeURIComponent)
  if (!Object.hasOwn(titles, parts[0])) parts[0]='home'
  return {parts,params:Object.fromEntries(new URLSearchParams(query || ''))}
}

async function render() {
  const version = ++renderVersion
  page.innerHTML = '<p class="muted" role="status">Loading…</p>'
  try {
    const {parts,params} = locationState()
    const title = titles[parts[0]]
    document.title = `${title} · Wim`
    document.querySelector('#breadcrumb').textContent = `Workspace / ${title}${parts[1] ? ' / Details' : ''}`
    document.querySelectorAll('nav a').forEach(item => {
      if (item.hash === href(parts[0])) item.setAttribute('aria-current','page')
      else item.removeAttribute('aria-current')
    })
    const handler = {home,tickets,objectives,inbox,network,profile}[parts[0]]
    const content = await handler(parts,params)
    if (version !== renderVersion) return
    page.innerHTML = content
    bindPage(parts)
    if (parts[0] !== 'inbox') refreshInboxBadge()
  } catch (error) {
    if (version !== renderVersion) return
    page.innerHTML = `${heading('Could not load this page')}<p class="error" role="alert">${html(error.message)}</p>
      <div><button data-action="retry">Try again</button></div>`
  }
}

function bindPage(parts) {
  const email = page.querySelector('#original-email')
  if (email) email.addEventListener('toggle', async () => {
    if (!email.open || email.dataset.loaded) return
    const content = email.querySelector('#email-content')
    content.textContent = 'Loading email…'
    try {
      const data = await api(`/tickets/${encodeURIComponent(email.dataset.key)}/email`)
      content.innerHTML = `<h3>${html(data.subject || 'Original email')}</h3><p class="muted">${html(formatDate(data.sent_at))}</p>
        <p class="pre">${html(data.text || 'No plain-text body is available.')}</p>`
      email.dataset.loaded = 'true'
    } catch (error) { content.textContent = error.message }
  })
  const input = page.querySelector('#search')
  if (!input) return
  if (input.hasAttribute('data-remote')) {
    input.addEventListener('search', () => runSearch())
    input.addEventListener('keydown', event => { if (event.key === 'Enter') runSearch() })
    function runSearch() {
      location.hash = queryLink(['network',parts[1] || 'conversations'],{q:input.value.trim()})
    }
  } else {
    input.addEventListener('input', () => {
      const term = input.value.trim().toLowerCase()
      for (const item of page.querySelectorAll('[data-search-text]')) item.hidden = !item.dataset.searchText.includes(term)
    })
  }
}

const lines = text => text.split('\n').map(item => item.trim()).filter(Boolean)
page.addEventListener('submit', async event => {
  const action = event.target.dataset.submit
  if (!action) return
  event.preventDefault()
  const form = event.target
  const control = event.submitter
  const body = Object.fromEntries(new FormData(form))
  const {parts} = locationState()
  if (control) control.disabled = true
  try {
    if (action === 'objective') {
      body.contacts_emails_to = body.contacts_emails_to.split(',').map(item => item.trim()).filter(Boolean)
      body.required_confirmations = lines(body.required_confirmations)
      flash(await api('/objectives/','POST',body))
      location.hash = href('objectives')
    } else if (action === 'delegate') {
      body.check_ins = lines(body.check_ins)
      const result = await api(`/tickets/${encodeURIComponent(parts[1])}/delegate`,'POST',body)
      flash(result.response)
      location.hash = href('tickets')
    } else if (action === 'respond') {
      const result = await api(`/inbox/${encodeURIComponent(parts[1])}/respond`,'POST',body)
      flash(result.response)
      await render()
    } else if (action === 'policies') {
      const path = form.dataset.provider === 'agentmail'
        ? '/auth/setup/policies' : `/profile/emails/${encodeURIComponent(parts[2])}/policies`
      await api(path,'PUT',body)
      flash('Policies saved.')
      location.hash = href('profile')
    } else if (action === 'connect') {
      const result = await api('/profile/emails/connect','POST',{
        email:body.email, connect_calendar:body.connect_calendar === 'on', return_to_profile:true
      })
      const url = new URL(result.url)
      if (!['https:','http:'].includes(url.protocol)) throw new Error('The authorization URL is invalid.')
      location.assign(url.href)
    }
  } catch (error) { flash(error.message) }
  finally { if (control) control.disabled = false }
})

page.addEventListener('click', async event => {
  const control = event.target.closest('button[data-action]')
  if (!control) return
  const {parts} = locationState()
  const action = control.dataset.action
  control.disabled = true
  try {
    if (action === 'retry') await render()
    else if (action === 'connect-calendar') {
      const result = await api('/profile/calendar/connect','POST')
      const authorization = new URL(result.url)
      if (authorization.origin !== 'https://accounts.google.com') throw new Error('Invalid Google authorization URL.')
      location.assign(authorization.href)
    } else if (action === 'disconnect-calendar') {
      if (confirm('Disconnect Google Calendar from Wim?')) {
        await api('/profile/calendar','DELETE')
        history.replaceState(null,'',href('profile'))
        await render()
        flash('Google Calendar disconnected.')
      }
    } else if (action === 'sign-out') {
      await api('/auth/logout','PATCH')
      sessionStorage.removeItem(sessionKey)
      location.replace('./#login')
    } else if (action === 'example-ticket') {
      page.querySelector('[name=instructions]').value = 'Reply to express my interest, ask for the relevant details, and check with me before committing to anything.'
    } else if (action === 'mark-read') {
      await api(`/inbox/${encodeURIComponent(parts[1])}/read`,'PATCH')
      await render()
    } else if (action === 'decline-ticket' && confirm('Dismiss this ticket?')) {
      await api(`/tickets/${encodeURIComponent(parts[1])}`,'DELETE')
      location.hash = href('tickets')
    } else if (['cancel','hand-back'].includes(action) && confirm(`${control.textContent}?`)) {
      flash(await api(`/objectives/${encodeURIComponent(parts[1])}/${action}`,'PATCH'))
      location.hash = href('objectives')
    }
  } catch (error) { flash(error.message) }
  finally { control.disabled = false }
})
