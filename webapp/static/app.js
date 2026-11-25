const $ = id => document.getElementById(id);
let mode = "login", socket = null, currentUsername = "";
function setMode(next) {
  mode = next;
  $("login-tab").classList.toggle("active", mode === "login");
  $("register-tab").classList.toggle("active", mode === "register");
  $("auth-submit").innerHTML = mode === "login" ? 'Log in <span>→</span>' : 'Create account <span>→</span>';
  $("password").autocomplete = mode === "login" ? "current-password" : "new-password";
  $("auth-error").textContent = "";
}
$("login-tab").onclick = () => setMode("login");
$("register-tab").onclick = () => setMode("register");

async function api(path, data) {
  const response = await fetch(path, {
    method: "POST",
    headers: {"Content-Type":"application/json"},
    credentials: "same-origin",
    body: JSON.stringify(data || {})
  });
  const result = await response.json().catch(() => ({}));
  if (!response.ok) throw new Error(result.detail || "The request could not be completed.");
  return result;
}
function showChat(username) {
  currentUsername = username;
  $("current-user").textContent = username;
  $("auth-view").classList.add("hidden");
  $("chat-view").classList.remove("hidden");
  connectSocket();
}
function connectSocket() {
  const scheme = location.protocol === "https:" ? "wss:" : "ws:";
  socket = new WebSocket(`${scheme}//${location.host}/ws`);
  $("connection-status").textContent = "Connecting…";
  socket.onopen = () => $("connection-status").textContent = "Connected";
  socket.onmessage = event => {
    const data = JSON.parse(event.data);
    if (data.type === "welcome") addSystem(data.message);
    if (data.type === "system") addSystem(data.message);
    if (data.type === "chat") addMessage(data);
    if (data.type === "users") renderUsers(data.users || []);
    if (data.type === "error") $("chat-error").textContent = data.message;
  };
  socket.onclose = event => {
    $("connection-status").textContent = "Disconnected";
    if (event.code === 4401) {
      $("chat-view").classList.add("hidden");
      $("auth-view").classList.remove("hidden");
      $("auth-error").textContent = "Please log in to join the room.";
    } else if (event.code === 4409) {
      $("chat-error").textContent = "This account is already connected in another browser.";
    }
  };
  socket.onerror = () => $("chat-error").textContent = "Chat connection error. Refresh and try again.";
}
function addSystem(message) {
  const el = document.createElement("div");
  el.className = "system";
  el.textContent = message;
  $("messages").append(el);
  scrollMessages();
}
function addMessage(data) {
  const el = document.createElement("div");
  el.className = "message" + (data.username === currentUsername ? " mine" : "");
  const meta = document.createElement("div");
  meta.className = "meta";
  meta.textContent = `${data.username === currentUsername ? "You" : data.username} · ${new Date().toLocaleTimeString([], {hour:"2-digit", minute:"2-digit"})}`;
  const bubble = document.createElement("div");
  bubble.className = "bubble";
  bubble.textContent = data.message;
  el.append(meta, bubble);
  $("messages").append(el);
  scrollMessages();
}
function scrollMessages() { $("messages").scrollTop = $("messages").scrollHeight; }
function renderUsers(users) {
  $("online-count").textContent = users.length;
  $("people").replaceChildren();
  users.forEach(username => {
    const el = document.createElement("div");
    el.className = "person";
    el.textContent = username;
    $("people").append(el);
  });
}
$("auth-form").addEventListener("submit", async event => {
  event.preventDefault();
  $("auth-error").textContent = "";
  const username = $("username").value.trim();
  const password = $("password").value;
  try {
    const result = await api(mode === "login" ? "/api/login" : "/api/register", {username, password});
    showChat(result.username);
  } catch (error) {
    $("auth-error").textContent = error.message;
  }
});
$("message-form").addEventListener("submit", event => {
  event.preventDefault();
  const input = $("message"), message = input.value.trim();
  if (!message || !socket || socket.readyState !== WebSocket.OPEN) return;
  socket.send(JSON.stringify({type:"chat", message}));
  input.value = "";
  $("chat-error").textContent = "";
});
$("logout").onclick = async () => {
  try { await api("/api/logout"); } catch (_) {}
  if (socket) socket.close();
  location.reload();
};
(async function boot() {
  try {
    const response = await fetch("/api/me", {credentials:"same-origin"});
    const result = await response.json();
    if (result.authenticated) showChat(result.username);
  } catch (_) {}
})();
