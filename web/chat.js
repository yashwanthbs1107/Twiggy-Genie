// web/chat.js — vanilla JS, no build step. Talks to our own REST API for
// profile/cart/orders, and to /api/chat (SSE) for the Gemini-driven agent,
// which itself talks to Twiggy only through the MCP server.
(() => {
  const state = {
    token: localStorage.getItem("twiggy_token") || null,
    profile: null,
    sessionId: localStorage.getItem("twiggy_session") || `s_${Math.random().toString(36).slice(2)}_${Date.now()}`,
  };
  localStorage.setItem("twiggy_session", state.sessionId);

  const el = (id) => document.getElementById(id);
  const onboard = el("onboard");
  const workspace = el("workspace");
  const profileChip = el("profileChip");
  const chatLog = el("chatLog");
  const cartBody = el("cartBody");
  const ordersBody = el("ordersBody");

  async function api(path, opts = {}) {
    const headers = { "Content-Type": "application/json", ...(opts.headers || {}) };
    if (state.token) headers.Authorization = `Bearer ${state.token}`;
    const res = await fetch(path, { ...opts, headers });
    const data = await res.json().catch(() => ({}));
    if (!res.ok) throw new Error(data.detail?.message || data.message || "Something went wrong. Please try again.");
    return data;
  }

  function parseAllergens(str) {
    return String(str || "")
      .split(",")
      .map((s) => s.trim().toLowerCase())
      .filter(Boolean);
  }

  function showWorkspace() {
    onboard.hidden = true;
    workspace.hidden = false;
    el("newChatBtn").hidden = false;
    el("signOutBtn").hidden = false;
    profileChip.hidden = false;
    el("profileCity").textContent = state.profile.city;
    el("profileDiet").textContent = state.profile.diet;
    el("profileAllergens").textContent = state.profile.allergens?.length
      ? ` · no ${state.profile.allergens.join(", ")}`
      : "";
    refreshCart();
    refreshOrders();
  }

  // ---------- Onboarding: quick eval-token path ----------
  el("profileForm").addEventListener("submit", async (e) => {
    e.preventDefault();
    const fd = new FormData(e.target);
    try {
      const { token } = await api("/api/eval/token", {
        method: "POST",
        body: JSON.stringify({
          city: fd.get("city"),
          diet: fd.get("diet"),
          allergens: parseAllergens(fd.get("allergens")),
          budget: Number(fd.get("budget")) || 500,
        }),
      });
      state.token = token;
      localStorage.setItem("twiggy_token", token);
      const me = await api("/api/auth/me");
      state.profile = me.user;
      showWorkspace();
    } catch (err) {
      alert(err.message);
    }
  });

  // ---------- Onboarding: real signup / login ----------
  let authMode = "signup";
  el("showSignup").addEventListener("click", () => {
    el("profileForm").closest(".onboard-card").hidden = true;
    el("authForm").hidden = false;
  });
  el("backToEval").addEventListener("click", () => {
    el("authForm").hidden = true;
    el("profileForm").closest(".onboard-card").hidden = false;
  });
  el("toggleAuthMode").addEventListener("click", () => {
    authMode = authMode === "signup" ? "login" : "signup";
    el("authTitle").textContent = authMode === "signup" ? "Create an account" : "Log in";
    el("authSubmit").textContent = authMode === "signup" ? "Create account" : "Log in";
    el("signupOnlyFields").hidden = authMode === "login";
    el("toggleAuthMode").textContent =
      authMode === "signup" ? "Already have an account? Log in" : "New here? Sign up";
  });
  el("authForm").addEventListener("submit", async (e) => {
    e.preventDefault();
    const fd = new FormData(e.target);
    const payload = {
      email: fd.get("email"),
      password: fd.get("password"),
      name: fd.get("name"),
      city: fd.get("city"),
      diet: fd.get("diet"),
      allergens: parseAllergens(fd.get("allergens")),
      budget: Number(fd.get("budget")) || 500,
    };
    try {
      const { token } = await api(authMode === "signup" ? "/api/auth/signup" : "/api/auth/login", {
        method: "POST",
        body: JSON.stringify(payload),
      });
      state.token = token;
      localStorage.setItem("twiggy_token", token);
      const me = await api("/api/auth/me");
      state.profile = me.user;
      showWorkspace();
    } catch (err) {
      alert(err.message);
    }
  });

  el("signOutBtn").addEventListener("click", () => {
    localStorage.removeItem("twiggy_token");
    location.reload();
  });
  el("newChatBtn").addEventListener("click", async () => {
    await api("/api/chat/reset", { method: "POST", body: JSON.stringify({ session_id: state.sessionId }) }).catch(() => {});
    chatLog.innerHTML = "";
    addAssistantBubble("New chat — what are you in the mood for?");
  });

  // ---------- Chat ----------
  function addRow(role, text) {
    const row = document.createElement("div");
    row.className = `chat-row ${role}`;
    const bubble = document.createElement("div");
    bubble.className = `bubble ${role}`;
    bubble.textContent = text;
    row.appendChild(bubble);
    chatLog.appendChild(row);
    chatLog.scrollTop = chatLog.scrollHeight;
    return bubble;
  }
  function addAssistantBubble(initialText = "") {
    return addRow("assistant", initialText);
  }
  function addToolTrace(name, phase, isError, extra) {
    const div = document.createElement("div");
    div.className = `tool-trace${isError ? " tc-error" : ""}`;
    const label = phase === "call" ? "→" : isError ? "✗" : "✓";
    div.innerHTML = `<span class="${isError ? "" : "tc-ok"}">${label}</span> <span class="tc-name">${name}</span>${extra ? " " + extra : ""}`;
    chatLog.appendChild(div);
    chatLog.scrollTop = chatLog.scrollHeight;
  }

  function summarizeToolArgs(name, args) {
    if (!args) return "";
    const keys = Object.keys(args);
    if (keys.length === 0) return "";
    return "(" + keys.map((k) => `${k}=${JSON.stringify(args[k])}`).join(", ") + ")";
  }

  el("chatForm").addEventListener("submit", async (e) => {
    e.preventDefault();
    const input = el("chatInput");
    const text = input.value.trim();
    if (!text) return;
    input.value = "";
    addRow("user", text);
    const sendBtn = el("sendBtn");
    sendBtn.disabled = true;

    const assistantBubble = addAssistantBubble("");
    let anyTouchedOrdersOrCart = false;

    try {
      const res = await fetch("/api/chat", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ token: state.token, session_id: state.sessionId, message: text }),
      });
      if (!res.ok || !res.body) throw new Error("Chat request failed");

      const reader = res.body.getReader();
      const decoder = new TextDecoder();
      let buf = "";
      while (true) {
        const { done, value } = await reader.read();
        if (done) break;
        buf += decoder.decode(value, { stream: true });
        const chunks = buf.split("\n\n");
        buf = chunks.pop();
        for (const chunk of chunks) {
          const line = chunk.trim();
          if (!line.startsWith("data:")) continue;
          const event = JSON.parse(line.slice(5).trim());
          handleEvent(event);
        }
      }
    } catch (err) {
      assistantBubble.textContent = assistantBubble.textContent || "Something went wrong. Please try again.";
    } finally {
      sendBtn.disabled = false;
      if (assistantBubble.textContent.trim() === "") assistantBubble.remove();
      if (anyTouchedOrdersOrCart) {
        refreshCart();
        refreshOrders();
      }
    }

    function handleEvent(event) {
      if (event.type === "text") {
        assistantBubble.textContent += event.delta;
        chatLog.scrollTop = chatLog.scrollHeight;
      } else if (event.type === "tool_call") {
        addToolTrace(event.name, "call", false, summarizeToolArgs(event.name, event.args));
      } else if (event.type === "tool_result") {
        addToolTrace(event.name, "result", event.isError);
        if (["add_to_cart", "view_cart", "preview_order", "place_order", "cancel_order", "track_order"].includes(event.name)) {
          anyTouchedOrdersOrCart = true;
        }
      } else if (event.type === "error") {
        assistantBubble.textContent += `\n⚠ ${event.message}`;
      } else if (event.type === "done") {
        // no-op: text already streamed
      }
    }
  });

  // ---------- Cart + orders side panel ----------
  async function refreshCart() {
    try {
      const cart = await api("/api/cart");
      if (!cart.items || cart.items.length === 0) {
        cartBody.innerHTML = `<p class="muted small">Nothing yet — ask Genie for something.</p>`;
        return;
      }
      const lines = cart.items
        .map((li) => {
          const vegClass = li.dish.veg_type === "veg" ? "" : "nonveg";
          return `<div class="cart-line">
            <span class="veg-mark ${vegClass}"></span>
            <span class="ci-name">${escapeHtml(li.dish.name)}</span>
            <span class="ci-qty">×${li.qty}</span>
            <span>₹${li.line_total}</span>
          </div>`;
        })
        .join("");
      cartBody.innerHTML =
        `<p class="muted small" style="margin:0 0 6px;">${escapeHtml(cart.restaurant_name || "")}</p>` +
        lines +
        `<div class="cart-total"><span>Total</span><span>₹${cart.total}</span></div>`;
    } catch {
      /* not logged in yet */
    }
  }

  async function refreshOrders() {
    try {
      const { orders } = await api("/api/orders");
      if (!orders || orders.length === 0) {
        ordersBody.innerHTML = `<p class="muted small">No orders this session.</p>`;
        return;
      }
      ordersBody.innerHTML = orders
        .slice(0, 6)
        .map(
          (o) => `<div class="order-card">
            <div class="order-id">${o.id}</div>
            <div class="small">${escapeHtml(o.items.map((i) => `${i.name} ×${i.qty}`).join(", "))}</div>
            <div class="small">₹${o.total} · ETA ${o.eta_minutes}m</div>
            <span class="status-pill ${o.status}">${o.status.replaceAll("_", " ")}</span>
          </div>`
        )
        .join("");

      const anyActive = orders.some((o) => !["DELIVERED", "CANCELLED"].includes(o.status));
      if (anyActive) setTimeout(refreshOrders, 5000);
    } catch {
      /* not logged in yet */
    }
  }

  function escapeHtml(s) {
    return String(s).replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
  }

  // ---------- Boot ----------
  (async function boot() {
    if (!state.token) return;
    try {
      const me = await api("/api/auth/me");
      state.profile = me.user;
      showWorkspace();
    } catch {
      localStorage.removeItem("twiggy_token");
      state.token = null;
    }
  })();
})();
