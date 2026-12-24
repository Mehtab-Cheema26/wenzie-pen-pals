(() => {
  "use strict";

  const dateFormat = new Intl.DateTimeFormat(undefined, {
    month: "short", day: "numeric", year: "numeric"
  });

  function formatDate(value) {
    const date = new Date(value);
    return Number.isNaN(date.valueOf()) ? "" : dateFormat.format(date);
  }

  function latestFirst(a, b) {
    return Date.parse(b.timestamp) - Date.parse(a.timestamp) || b.id - a.id;
  }

  function createElement(tag, className, text) {
    const element = document.createElement(tag);
    element.className = className;
    element.textContent = text;
    return element;
  }

  function conversationLink(inboxPath, username) {
    const url = new URL(inboxPath, location.href);
    url.searchParams.set("with", username);
    const link = createElement("a", "mail-text-link", "Open conversation →");
    link.href = url.href;
    return link;
  }

  function initOutbox() {
    const outbox = document.getElementById("outbox");
    if (!outbox) return;

    const list = document.getElementById("outbox-list");
    const status = document.getElementById("outbox-status");
    const more = document.getElementById("outbox-more");
    const retry = document.getElementById("outbox-retry");
    const statuses = {pending: "Pending", accepted: "Accepted", declined: "Declined"};
    let letters = [];
    let expanded = false;
    let sequence = 0;

    function render() {
      const rows = document.createDocumentFragment();
      for (const letter of (expanded ? letters : letters.slice(0, 4))) {
        const entry = document.createElement("details");
        entry.className = "outbox-entry";
        const summary = document.createElement("summary");
        const badge = createElement("span", "outbox-status", statuses[letter.status] || "Sent");
        badge.dataset.status = letter.status;
        const date = createElement("time", "outbox-meta", formatDate(letter.timestamp));
        date.dateTime = letter.timestamp;
        summary.append(createElement("span", "outbox-preview", letter.content), date, badge);
        entry.append(summary, createElement("p", "outbox-body", letter.content));
        const recipient = letter.receiver_username;
        if (letter.status === "accepted" && recipient) {
          const connection = createElement("div", "outbox-connection", "Accepted by " + recipient);
          connection.append(conversationLink(outbox.dataset.inbox, recipient));
          entry.append(connection);
        }
        rows.append(entry);
      }
      list.replaceChildren(rows);
      status.textContent = letters.length ? "" : "Your sent letters and their delivery status will appear here.";
      more.hidden = letters.length <= 4;
      more.textContent = expanded ? "Show fewer letters" : "Show all " + letters.length + " letters";
      more.setAttribute("aria-expanded", String(expanded));
    }

    async function refresh() {
      const version = ++sequence;
      retry.hidden = true;
      list.setAttribute("aria-busy", "true");
      try {
        const result = await window.wenzieRequest(outbox.dataset.url + "?message_type=letter");
        if (version !== sequence) return;
        letters = result.filter(letter => letter.message_type === "letter").sort(latestFirst);
        render();
      } catch (error) {
        if (version !== sequence) return;
        status.textContent = "We couldn’t load your outbox. " + error.message;
        retry.hidden = false;
      } finally {
        if (version === sequence) list.removeAttribute("aria-busy");
      }
    }

    retry.addEventListener("click", refresh);
    more.addEventListener("click", () => {
      expanded = !expanded;
      render();
    });
    refresh();
    return refresh;
  }

  function initComposer(refreshOutbox) {
    const form = document.getElementById("letter-form");
    if (!form) return;
    const field = document.getElementById("letter-body");
    const count = document.getElementById("letter-count");
    const note = document.getElementById("draft-note");
    const switchDraft = document.getElementById("switch-draft");
    const result = document.getElementById("compose-result");
    const submit = document.getElementById("send-letter");
    const label = submit.firstElementChild;
    const idleLabel = label.textContent;
    const guest = form.dataset.writer === "guest";
    const draftKey = "wenzie:letter:" + form.dataset.writer;
    const guestKey = "wenzie:letter:guest";
    const transferKey = "wenzie:take-guest-draft";
    const earlierKey = draftKey + ":earlier";
    let earlierDrafts = [];

    function saveEarlierDrafts() {
      switchDraft.hidden = !earlierDrafts.length;
      try {
        if (earlierDrafts.length) sessionStorage.setItem(earlierKey, JSON.stringify(earlierDrafts));
        else sessionStorage.removeItem(earlierKey);
      } catch {
        // Keep earlier drafts in memory when storage is unavailable.
      }
    }

    function saveDraft() {
      count.textContent = field.value.length.toLocaleString() + " / 4,000";
      try {
        if (field.value) {
          sessionStorage.setItem(draftKey, field.value);
        } else {
          sessionStorage.removeItem(draftKey);
        }
        note.hidden = !field.value;
        return true;
      } catch {
        note.hidden = true;
        return false;
      }
    }

    try {
      const stored = sessionStorage.getItem(draftKey);
      if (stored) field.value = stored;
      const earlier = JSON.parse(sessionStorage.getItem(earlierKey) || "[]");
      if (Array.isArray(earlier)) earlierDrafts = earlier.filter(draft => typeof draft === "string" && draft);
      if (!guest && sessionStorage.getItem(transferKey)) {
        const guestDraft = sessionStorage.getItem(guestKey);
        if (guestDraft) {
          if (stored && stored !== guestDraft) earlierDrafts.unshift(stored);
          field.value = guestDraft;
          sessionStorage.removeItem(guestKey);
        }
        sessionStorage.removeItem(transferKey);
      }
    } catch {
      // The editor remains usable if the browser disables tab storage.
    }
    saveEarlierDrafts();
    saveDraft();
    switchDraft.addEventListener("click", () => {
      const next = earlierDrafts.shift();
      if (field.value) earlierDrafts.push(field.value);
      field.value = next;
      saveEarlierDrafts();
      field.dispatchEvent(new Event("input"));
      field.focus();
    });
    field.addEventListener("input", () => {
      field.setCustomValidity("");
      result.replaceChildren();
      saveDraft();
    });

    function loginUrl() {
      const url = new URL(form.dataset.login, location.href);
      url.searchParams.set("next", location.pathname + "#letter-body");
      return url.href;
    }

    function prepareTransfer() {
      try {
        if (field.value) sessionStorage.setItem(transferKey, "1");
      } catch {
        // Browsers without tab storage can still sign in.
      }
    }

    if (guest) {
      document.addEventListener("click", event => {
        const link = event.target.closest("a[href]");
        if (link && link.origin === location.origin &&
            (link.pathname === form.dataset.login || link.pathname === form.dataset.register)) {
          prepareTransfer();
        }
      });
    }

    form.addEventListener("submit", async event => {
      event.preventDefault();
      if (submit.disabled) return;
      const original = field.value;
      const content = original.trim();
      if (!content) {
        field.setCustomValidity("Write a few words before sending your letter.");
        field.reportValidity();
        return;
      }
      if (guest) {
        if (saveDraft()) {
          prepareTransfer();
          location.assign(loginUrl());
        } else {
          result.dataset.type = "error";
          result.textContent = "Your browser couldn’t save this draft. Copy your letter before signing in. ";
          const loginLink = createElement("a", "mail-text-link", "Sign in");
          loginLink.href = loginUrl();
          result.append(loginLink);
        }
        return;
      }

      submit.disabled = true;
      switchDraft.disabled = true;
      label.textContent = "Sending…";
      result.replaceChildren();
      form.setAttribute("aria-busy", "true");
      try {
        await window.wenzieRequest(form.action, {method: "POST", body: {content}});
        const restoredEarlier = field.value === original && earlierDrafts.length > 0;
        if (field.value === original) {
          field.value = earlierDrafts.shift() || "";
          saveEarlierDrafts();
        }
        saveDraft();
        result.dataset.type = "success";
        result.textContent = restoredEarlier
          ? "Letter sent! Your earlier draft is ready to finish."
          : "Letter sent! You can follow its status in your outbox.";
        if (refreshOutbox) refreshOutbox();
      } catch (error) {
        result.dataset.type = "error";
        if (/no (eligible|available) (user|pen pal|recipient)/i.test(error.message)) {
          result.textContent = "There isn’t a new pen pal available right now. Your letter is still here.";
        } else {
          result.textContent = error.status ? error.message : "We couldn’t confirm delivery. Check your outbox before trying again.";
        }
        if (error.status === 401 || error.status === 403) {
          const signIn = createElement("a", "mail-text-link", "Sign in again");
          signIn.href = loginUrl();
          result.append(" ", signIn);
        }
      } finally {
        form.removeAttribute("aria-busy");
        label.textContent = idleLabel;
        submit.disabled = false;
        switchDraft.disabled = false;
      }
    });
  }

  function initIncoming() {
    const section = document.getElementById("incoming-mail");
    if (!section) return;
    const list = document.getElementById("incoming-list");
    const status = document.getElementById("incoming-status");
    const empty = document.getElementById("incoming-empty");
    const refreshButton = document.getElementById("incoming-refresh");
    const feedback = document.getElementById("decision-result");
    const template = document.getElementById("incoming-card");
    let decisionsInProgress = 0;

    function displayLetter(letter) {
      const card = template.content.firstElementChild.cloneNode(true);
      const name = letter.sender_username || letter.sender?.username || "A pen pal";
      const date = card.querySelector("time");
      date.dateTime = letter.timestamp;
      date.textContent = formatDate(letter.timestamp);
      card.querySelector(".sender-initial").textContent = Array.from(name)[0].toLocaleUpperCase();
      card.querySelector(".letter-sender").textContent = name;
      card.querySelector(".letter-content").textContent = letter.content;
      const accept = card.querySelector(".accept-letter");
      const decline = card.querySelector(".decline-letter");
      const prompt = card.querySelector(".decision-prompt");
      const errorBox = card.querySelector(".letter-error");
      let confirming = false;

      function askDecline(active) {
        confirming = active;
        prompt.hidden = !active;
        accept.textContent = active ? "Cancel" : "Accept letter";
        decline.textContent = active ? "Confirm decline" : "Decline";
        if (active) accept.focus();
        else decline.focus();
      }

      async function decide(action) {
        const accepting = action === "accept";
        const path = accepting ? section.dataset.acceptUrl : section.dataset.declineUrl;
        const url = path.replace("/0/", "/" + encodeURIComponent(letter.id) + "/");
        accept.disabled = decline.disabled = refreshButton.disabled = true;
        decisionsInProgress++;
        errorBox.textContent = "";
        card.setAttribute("aria-busy", "true");
        try {
          await window.wenzieRequest(url, {method: "POST"});
          card.remove();
          empty.hidden = list.childElementCount > 0;
          window.wenzieSetPending?.(list.childElementCount);
          feedback.textContent = accepting ? "You and " + name + " are now pen pals." : "Letter declined.";
          if (accepting) {
            feedback.append(conversationLink(section.dataset.inbox, name));
          }
          feedback.focus();
        } catch (error) {
          errorBox.dataset.type = "error";
          errorBox.textContent = error.status === 404
            ? "This letter is no longer pending. Refresh Incoming for the latest letters."
            : (error.message || "We couldn’t update this letter. Try again.");
        } finally {
          decisionsInProgress--;
          refreshButton.disabled = decisionsInProgress > 0;
          accept.disabled = decline.disabled = false;
          card.removeAttribute("aria-busy");
        }
      }

      accept.addEventListener("click", () => confirming ? askDecline(false) : decide("accept"));
      decline.addEventListener("click", () => confirming ? decide("decline") : askDecline(true));
      return card;
    }

    async function refresh() {
      if (refreshButton.disabled) return;
      refreshButton.disabled = true;
      list.setAttribute("aria-busy", "true");
      list.inert = true;
      status.textContent = "Loading incoming letters…";
      try {
        const letters = await window.wenzieRequest(section.dataset.url);
        list.replaceChildren(...letters.sort(latestFirst).map(displayLetter));
        window.wenzieSetPending?.(letters.length);
        status.textContent = "";
        empty.hidden = letters.length > 0;
      } catch (error) {
        status.textContent = "We couldn’t refresh Incoming. " + error.message;
      } finally {
        list.inert = false;
        list.removeAttribute("aria-busy");
        refreshButton.disabled = false;
      }
    }
    refreshButton.addEventListener("click", refresh);
    refresh();
  }

  initComposer(initOutbox());
  initIncoming();
})();
