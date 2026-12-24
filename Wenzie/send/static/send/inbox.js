(() => {
  'use strict';

  const el = (name) => document.getElementById('ib-' + name);
  const api = window.wenzieRequest;
  const drafts = new Map();
  const sending = new Set();
  const timeFormat = new Intl.DateTimeFormat(undefined, {
    month: 'short', day: 'numeric', year: 'numeric', hour: 'numeric', minute: '2-digit',
  });
  let contacts = [];
  let unread = new Set();
  let thread = null;
  let mailboxBusy = false;
  let nextMailboxCheck = 0;
  let listSignature = '';
  let feedbackKey = '';

  function feedback(key, message, retry, actionLabel = 'Try again') {
    feedbackKey = key;
    el('feedback-text').textContent = message;
    el('retry').hidden = !retry;
    el('retry').textContent = actionLabel;
    el('retry').onclick = retry || null;
    el('feedback').hidden = false;
  }

  function failure(key, error, message, retry) {
    if (error.status === 401 || (error.status === 403 && /not provided|not authenticated/i.test(error.message))) {
      const url = new URL(el('workspace').dataset.loginUrl, location.href);
      url.searchParams.set('next', location.pathname + location.search);
      feedback('session', 'Sign in again to continue using your inbox.', () => location.assign(url), 'Sign in');
      return;
    }
    feedback(key, message, retry);
  }

  function clearFeedback(key) {
    if (!key || feedbackKey === key) {
      el('feedback').hidden = true;
      feedbackKey = '';
    }
  }

  function avatar(node, person) {
    node.textContent = Array.from(person.username)[0].toLocaleUpperCase();
    node.dataset.tone = String(person.id % 4);
  }

  function showContacts() {
    const filter = el('search').value.trim().toLocaleLowerCase();
    const visible = contacts.filter((person) => person.username.toLocaleLowerCase().includes(filter));
    const signature = JSON.stringify(visible.map((person) => [
      person.id, person.username, unread.has(person.username), person.id === thread?.person.id,
    ]));
    el('contacts').hidden = contacts.length === 0;
    el('search-wrap').hidden = contacts.length < 2 && !filter;
    el('no-match').hidden = !contacts.length || visible.length > 0;
    el('count').textContent = contacts.length;
    if (listSignature === signature) return;
    listSignature = signature;

    const focusedId = el('people').contains(document.activeElement) ? document.activeElement.dataset.id : null;
    const fragment = document.createDocumentFragment();
    for (const person of visible) {
      const item = document.createElement('li');
      const button = document.createElement('button');
      button.className = 'ib-person';
      button.type = 'button';
      button.dataset.id = person.id;
      if (thread?.person.id === person.id) button.setAttribute('aria-current', 'true');
      const initial = document.createElement('span');
      initial.className = 'ib-avatar';
      initial.setAttribute('aria-hidden', 'true');
      avatar(initial, person);
      const name = document.createElement('span');
      name.className = 'ib-person-name';
      name.dir = 'auto';
      name.textContent = person.username;
      button.append(initial, name);
      if (unread.has(person.username)) {
        const badge = document.createElement('span');
        badge.className = 'ib-person-unread';
        badge.textContent = 'Unread';
        button.append(badge);
      }
      button.addEventListener('click', () => navigate(person));
      item.append(button);
      fragment.append(item);
    }
    el('people').replaceChildren(fragment);
    if (focusedId) el('people').querySelector('[data-id="' + focusedId + '"]')?.focus();
  }

  function displayWelcome() {
    const hasContacts = contacts.length > 0;
    el('workspace').dataset.view = hasContacts ? 'contacts' : 'empty';
    el('welcome-title').textContent = hasContacts ? 'Choose a pen pal' : 'No conversations yet';
    el('welcome-note').textContent = hasContacts
      ? 'Select a name to open your conversation.'
      : 'An accepted letter starts a conversation. Write to someone new or check your incoming letters.';
    el('write').hidden = hasContacts;
    el('welcome').hidden = false;
    el('thread').hidden = true;
  }

  function updateComposer() {
    const busy = sending.has(thread?.person.id);
    el('message').disabled = busy;
    el('send').disabled = busy || !el('message').value.trim();
    el('form').setAttribute('aria-busy', String(busy));
  }

  function openThread(person, moveFocus = false) {
    if (thread && thread.person.id === person?.id) return;
    if (thread?.socket) thread.socket.close();
    thread = null;
    clearFeedback('history');
    clearFeedback('read');
    clearFeedback('send');
    if (!person) {
      displayWelcome();
      showContacts();
      return;
    }
    const current = { person, ids: new Set(), afterId: 0, lastReceived: 0, readThrough: 0, nextCheck: 0, socket: null };
    thread = current;
    el('workspace').dataset.view = 'thread';
    el('thread').hidden = false;
    el('welcome').hidden = true;
    el('history').replaceChildren();
    el('history').setAttribute('aria-busy', 'true');
    el('name').textContent = person.username;
    avatar(el('thread-avatar'), person);
    el('message').value = drafts.get(person.id) || '';
    el('thread-status').textContent = 'Loading conversation…';
    el('thread-status').hidden = false;
    updateComposer();
    showContacts();
    if (moveFocus) el('name').focus({ preventScroll: true });
    loadHistory(current);
    if (window.WebSocket) {
      const url = new URL('/ws/chat/' + person.id + '/', location.href);
      url.protocol = location.protocol === 'https:' ? 'wss:' : 'ws:';
      try {
        current.socket = new WebSocket(url);
        current.socket.onmessage = () => loadHistory(current);
      } catch {
        // Regular history refreshes also deliver replies on HTTP-only hosts.
      }
    }
  }

  function navigate(person) {
    const previous = thread?.person.id;
    const url = new URL(location.href);
    if (person) url.searchParams.set('with', person.username);
    else url.searchParams.delete('with');
    if (url.href !== location.href) history.pushState(null, '', url);
    openThread(person, true);
    if (!person && previous) el('people').querySelector('[data-id="' + previous + '"]')?.focus();
  }

  function matchLocation() {
    const name = new URL(location.href).searchParams.get('with');
    const person = contacts.find((contact) => contact.username === name);
    if (name && !person) feedback('contact', 'This pen pal is unavailable in your inbox.');
    else clearFeedback('contact');
    openThread(person);
  }

  async function loadMailbox() {
    if (mailboxBusy) return;
    mailboxBusy = true;
    nextMailboxCheck = Date.now() + 20000;
    try {
      const [people, data] = await Promise.all([
        api('/api/users/'), api('/api/messages/unread_chat_senders/'),
      ]);
      contacts = people.sort((a, b) => a.username.localeCompare(b.username));
      unread = new Set(data.unread_senders);
      el('loading').hidden = true;
      clearFeedback('mailbox');
      matchLocation();
      showContacts();
    } catch (error) {
      if (el('workspace').dataset.view === 'loading') el('loading').textContent = 'Your inbox couldn’t load.';
      failure('mailbox', error, 'Couldn’t refresh your pen pals. Check your connection and try again.', loadMailbox);
    } finally {
      mailboxBusy = false;
    }
  }

  function nearEnd() {
    const log = el('history');
    return log.scrollHeight - log.scrollTop - log.clientHeight < 64;
  }

  function addRows(current, rows, follow = false) {
    const log = el('history');
    const nearBottom = nearEnd();
    for (const row of rows) {
      if (current.ids.has(row.id)) continue;
      current.ids.add(row.id);
      const bubble = document.createElement('article');
      bubble.className = 'ib-bubble';
      bubble.dataset.id = row.id;
      bubble.dataset.mine = Boolean(row.is_sent);
      const letter = row.message_type === 'letter';
      bubble.dataset.letter = letter;
      if (!row.is_sent && !letter) current.lastReceived = Math.max(current.lastReceived, row.id);
      if (letter) {
        const label = document.createElement('strong');
        label.textContent = 'Introductory letter';
        bubble.append(label);
      }
      const content = document.createElement('p');
      content.dir = 'auto';
      content.textContent = row.content;
      const metadata = document.createElement('small');
      const time = document.createElement('time');
      time.dateTime = row.timestamp;
      time.textContent = timeFormat.format(new Date(row.timestamp));
      metadata.append((row.is_sent ? 'You' : current.person.username) + ' · ', time);
      bubble.append(content, metadata);
      // A confirmed HTTP send can arrive before an earlier message's history refresh.
      if (log.lastElementChild && Number(log.lastElementChild.dataset.id) > row.id) {
        const next = Array.from(log.children).find((item) => Number(item.dataset.id) > row.id);
        log.insertBefore(bubble, next);
      } else {
        log.append(bubble);
      }
    }
    if (nearBottom || follow) log.scrollTop = log.scrollHeight;
    el('thread-status').hidden = current.ids.size > 0;
    if (!current.ids.size) el('thread-status').textContent = 'Send the first message in this conversation.';
  }

  async function markRead(current) {
    if (document.hidden || thread !== current || current.marking || !nearEnd()) return;
    const latest = current.lastReceived;
    if (!latest || (latest <= current.readThrough && !unread.has(current.person.username))) return;
    current.marking = true;
    try {
      await api('/api/messages/mark_chat_with_user_read/' + encodeURIComponent(current.person.username) + '/', {
        method: 'POST', body: { through_id: latest },
      });
      current.readThrough = latest;
      unread.delete(current.person.username);
      if (thread === current) clearFeedback('read');
      showContacts();
    } catch (error) {
      if (thread === current) failure('read', error, 'Couldn’t update the read status.', () => markRead(current));
    } finally {
      current.marking = false;
    }
  }

  async function loadHistory(current) {
    if (thread !== current || document.hidden) return;
    if (current.loading) {
      current.again = true;
      return;
    }
    current.loading = true;
    current.nextCheck = Date.now() + (current.socket?.readyState === 1 ? 20000 : 5000);
    try {
      const query = new URLSearchParams({ include_letter: '1' });
      if (current.afterId) query.set('after_id', current.afterId);
      const url = '/api/messages/chatlog/' + encodeURIComponent(current.person.username) + '/?' + query;
      const rows = await api(url);
      if (thread !== current) return;
      addRows(current, rows);
      for (const row of rows) current.afterId = Math.max(current.afterId, row.id);
      clearFeedback('history');
      await markRead(current);
    } catch (error) {
      if (thread === current) {
        el('thread-status').hidden = true;
        failure('history', error, 'Couldn’t sync this conversation.', () => loadHistory(current));
      }
    } finally {
      current.loading = false;
      if (thread === current) {
        el('history').setAttribute('aria-busy', 'false');
        if (current.again) {
          current.again = false;
          loadHistory(current);
        }
      }
    }
  }

  el('form').addEventListener('submit', async (event) => {
    event.preventDefault();
    const current = thread;
    const content = el('message').value.trim();
    if (!current || !content || sending.has(current.person.id)) return;
    sending.add(current.person.id);
    updateComposer();
    try {
      const row = await api('/api/messages/send_chat/', {
        method: 'POST', body: { receiver_id: current.person.id, content },
      });
      drafts.delete(current.person.id);
      if (thread?.person.id === current.person.id) {
        el('message').value = '';
        addRows(thread, [{ ...row, is_sent: true }], true);
        clearFeedback('send');
      }
    } catch (error) {
      if (thread?.person.id === current.person.id) {
        failure('send', error, error.status === 400 ? error.message : 'Couldn’t confirm your message was sent. Your draft is still here.');
        loadHistory(thread);
      }
    } finally {
      sending.delete(current.person.id);
      updateComposer();
      if (thread?.person.id === current.person.id) el('message').focus({ preventScroll: true });
    }
  });

  el('message').addEventListener('input', () => {
    if (thread) drafts.set(thread.person.id, el('message').value);
    updateComposer();
  });
  el('message').addEventListener('keydown', (event) => {
    if ((event.ctrlKey || event.metaKey) && event.key === 'Enter' && !event.isComposing) {
      event.preventDefault();
      el('form').requestSubmit();
    }
  });
  el('back').addEventListener('click', () => navigate(null));
  el('search').addEventListener('input', showContacts);
  el('history').addEventListener('scroll', () => { if (thread) markRead(thread); }, { passive: true });
  window.addEventListener('popstate', matchLocation);
  document.addEventListener('visibilitychange', () => {
    if (!document.hidden) {
      loadMailbox();
      if (thread) loadHistory(thread);
    }
  });
  window.setInterval(() => {
    if (document.hidden) return;
    if (Date.now() >= nextMailboxCheck) loadMailbox();
    if (thread && Date.now() >= thread.nextCheck) loadHistory(thread);
  }, 5000);
  loadMailbox();
})();
