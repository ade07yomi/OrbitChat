const $ = id => document.getElementById(id);
let mode = "login", socket = null, currentUsername = "";
let peerConnection = null;
let localStream = null;
let callPartner = null;
let pendingOffer = null;
let iceQueue = [];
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
    if (data.type === "call_signal") {
      handleCallSignal(data).catch(error => {
        console.error("Call signalling error:", error);
        updateCallStatus("There was a problem with the call.");
      });
    }
    if (data.type === "call_error") {
      updateCallStatus(data.message);
    }
  };

  socket.onclose = event => {
    cleanupCall();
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

    const name = document.createElement("span");
    name.textContent = username;
    el.append(name);

    if (username !== currentUsername) {
      const callButton = document.createElement("button");
      callButton.type = "button";
      callButton.textContent = "Call";
      callButton.className = "call-button";

      callButton.onclick = () => startCall(username);

      el.append(callButton);
    }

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


// ========================================
// ORBITCHAT ONE-TO-ONE VOICE CALL SYSTEM
// ========================================

const rtcConfiguration = {
  iceServers: [
    { urls: "stun:stun.l.google.com:19302" }
  ]
};

function updateCallStatus(message) {
  $("call-status").textContent = message;
}

function sendCallSignal(username, signal, data = {}) {
  if (!socket || socket.readyState !== WebSocket.OPEN) {
    updateCallStatus("Chat connection is unavailable.");
    return;
  }

  socket.send(JSON.stringify({
    type: "call_signal",
    to: username,
    signal,
    data
  }));
}

async function getMicrophone() {
  if (!navigator.mediaDevices || !navigator.mediaDevices.getUserMedia) {
    throw new Error("Microphone access requires HTTPS or localhost.");
  }

  return navigator.mediaDevices.getUserMedia({
    audio: {
      echoCancellation: true,
      noiseSuppression: true,
      autoGainControl: true
    },
    video: false
  });
}

function createPeerConnection() {
  peerConnection = new RTCPeerConnection(rtcConfiguration);

  peerConnection.onicecandidate = event => {
    if (event.candidate && callPartner) {
      sendCallSignal(callPartner, "ice", {
        candidate: event.candidate
      });
    }
  };

  peerConnection.ontrack = event => {
    $("remote-audio").srcObject = event.streams[0];
    $("remote-audio").play().catch(() => {
      updateCallStatus("Tap the page to enable audio playback.");
    });
  };

  peerConnection.onconnectionstatechange = () => {
    if (!peerConnection) return;

    const state = peerConnection.connectionState;

    if (state === "connected") {
      updateCallStatus("Connected to " + callPartner);
      $("end-call").classList.remove("hidden");
    }

    if (state === "failed" || state === "disconnected") {
      updateCallStatus("Call connection interrupted.");
    }
  };

  if (localStream) {
    localStream.getTracks().forEach(track => {
      peerConnection.addTrack(track, localStream);
    });
  }

  return peerConnection;
}

async function startCall(username) {
  if (callPartner || peerConnection) {
    alert("You are already in a call.");
    return;
  }

  try {
    callPartner = username;
    updateCallStatus("Calling " + username + "...");

    localStream = await getMicrophone();
    createPeerConnection();

    const offer = await peerConnection.createOffer();
    await peerConnection.setLocalDescription(offer);

    sendCallSignal(username, "offer", {
      description: peerConnection.localDescription
    });

    $("end-call").classList.remove("hidden");

  } catch (error) {
    console.error("Could not start call:", error);
    updateCallStatus(error.message || "Could not start call.");
    await cleanupCall();
  }
}

async function acceptCall() {
  if (!pendingOffer || !callPartner) return;

  try {
    updateCallStatus("Connecting to " + callPartner + "...");

    localStream = await getMicrophone();
    createPeerConnection();

    await peerConnection.setRemoteDescription(
      new RTCSessionDescription(pendingOffer)
    );

    const answer = await peerConnection.createAnswer();
    await peerConnection.setLocalDescription(answer);

    sendCallSignal(callPartner, "answer", {
      description: peerConnection.localDescription
    });

    pendingOffer = null;

    for (const candidate of iceQueue) {
      await peerConnection.addIceCandidate(
        new RTCIceCandidate(candidate)
      );
    }

    iceQueue = [];

  } catch (error) {
    console.error("Could not accept call:", error);
    updateCallStatus(error.message || "Could not accept call.");
    await cleanupCall();
  }
}
  
async function handleCallSignal(data) {
  const sender = data.from;
  const signal = data.signal;
  const signalData = data.data || {};

  // Incoming call
  if (signal === "offer") {
    if (callPartner || peerConnection) {
      sendCallSignal(sender, "reject", {});
      return;
    }

    callPartner = sender;
    pendingOffer = signalData.description;

    $("incoming-caller").textContent =
      sender + " is calling you.";

    $("incoming-call-panel").classList.remove("hidden");

    updateCallStatus("Incoming call from " + sender);
    return;
  }

  if (sender !== callPartner) return;

  // Receive answer
  if (signal === "answer" && peerConnection) {
    await peerConnection.setRemoteDescription(
      new RTCSessionDescription(signalData.description)
    );

    for (const candidate of iceQueue) {
      await peerConnection.addIceCandidate(
        new RTCIceCandidate(candidate)
      );
    }

    iceQueue = [];
    return;
  }

  // Receive ICE candidate
  if (signal === "ice") {
    const candidate = signalData.candidate;

    if (!candidate) return;

    if (peerConnection && peerConnection.remoteDescription) {
      await peerConnection.addIceCandidate(
        new RTCIceCandidate(candidate)
      );
    } else {
      iceQueue.push(candidate);
    }

    return;
  }

  // Call rejected
  if (signal === "reject") {
    updateCallStatus(sender + " declined the call.");
    await cleanupCall();
    return;
  }

  // Call ended
  if (signal === "end") {
    updateCallStatus(sender + " ended the call.");
    await cleanupCall();
  }
}

async function endCall() {
  if (callPartner) {
    sendCallSignal(callPartner, "end", {});
  }

  updateCallStatus("Call ended.");
  await cleanupCall();
}

async function cleanupCall() {
  if (peerConnection) {
    peerConnection.ontrack = null;
    peerConnection.onicecandidate = null;
    peerConnection.close();
    peerConnection = null;
  }

  if (localStream) {
    localStream.getTracks().forEach(track => track.stop());
    localStream = null;
  }

  $("remote-audio").srcObject = null;
  $("end-call").classList.add("hidden");

  callPartner = null;
  pendingOffer = null;
  iceQueue = [];
}

$("end-call").onclick = endCall;

async function rejectCall() {
  if (callPartner) {
    sendCallSignal(callPartner, "reject", {});
  }

  $("incoming-call-panel").classList.add("hidden");

  updateCallStatus("Call declined.");
  await cleanupCall();
}

$("accept-call").onclick = acceptCall;
$("reject-call").onclick = rejectCall;
