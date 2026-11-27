
"use strict";

// ==================================================
// ORBITCHAT - BROWSER CLIENT
// Authentication, messaging and WebRTC audio calls
// ==================================================


// --------------------------------------------------
// DOM ELEMENTS
// --------------------------------------------------

const $ = (id) => document.getElementById(id);

const authView = $("auth-view");
const chatView = $("chat-view");

const loginTab = $("login-tab");
const registerTab = $("register-tab");
const authForm = $("auth-form");
const authSubmit = $("auth-submit");
const usernameInput = $("username");
const passwordInput = $("password");
const authError = $("auth-error");

const currentUserElement = $("current-user");
const connectionStatus = $("connection-status");
const logoutButton = $("logout");

const onlineCount = $("online-count");
const peopleContainer = $("people");

const messagesContainer = $("messages");
const messageForm = $("message-form");
const messageInput = $("message");
const chatError = $("chat-error");

// Existing call elements
const callPanel = $("call-panel");
const callStatus = $("call-status");
const endCallButton = $("end-call");

const incomingCallPanel = $("incoming-call-panel");
const incomingCaller = $("incoming-caller");
const acceptCallButton = $("accept-call");
const rejectCallButton = $("reject-call");

const remoteAudio = $("remote-audio");

// New controls (the updated HTML will provide these)
const muteCallButton = $("mute-call");
const cancelCallButton = $("cancel-call");
const callPartnerElement = $("call-partner");
const callDurationElement = $("call-duration");
const callStateElement = $("call-state");
const callAvatarElement = $("call-avatar");


// --------------------------------------------------
// APPLICATION STATE
// --------------------------------------------------

let currentUser = null;
let authMode = "login";

let socket = null;
let reconnectTimer = null;
let manuallyDisconnected = false;

let onlineUsers = [];

let peerConnection = null;
let localStream = null;

let callPartner = null;
let pendingOffer = null;

let callState = "idle";
let isMuted = false;

let iceQueue = [];

let callStartedAt = null;
let callDurationTimer = null;


// --------------------------------------------------
// WEBRTC CONFIGURATION
// --------------------------------------------------

const rtcConfiguration = {
    iceServers: [
        {
            urls: "stun:stun.l.google.com:19302"
        }
    ]
};


// --------------------------------------------------
// GENERAL HELPERS
// --------------------------------------------------

function showElement(element) {
    if (element) {
        element.hidden = false;
    }
}

function hideElement(element) {
    if (element) {
        element.hidden = true;
    }
}

function setText(element, value) {
    if (element) {
        element.textContent = value;
    }
}

function showAuthError(message) {
    setText(authError, message);
    showElement(authError);
}

function clearAuthError() {
    setText(authError, "");
    hideElement(authError);
}

function showChatError(message) {
    setText(chatError, message);
    showElement(chatError);
}

function clearChatError() {
    setText(chatError, "");
    hideElement(chatError);
}

function setConnectionStatus(message, connected = false) {
    setText(connectionStatus, message);

    if (connectionStatus) {
        connectionStatus.classList.toggle(
            "connected",
            connected
        );
    }
}

function setCallState(state, message) {
    callState = state;

    setText(callStateElement, state);
    setText(callStatus, message || state);

    if (callPanel) {
        callPanel.dataset.state = state;
    }
}

function sendSocketMessage(payload) {
    if (!socket || socket.readyState !== WebSocket.OPEN) {
        return false;
    }

    socket.send(JSON.stringify(payload));
    return true;
}

function sendCallSignal(signal, data = {}) {
    if (!callPartner) {
        return false;
    }

    return sendSocketMessage({
        type: "call_signal",
        to: callPartner,
        signal,
        data
    });
}

function formatDuration(seconds) {
    const minutes = Math.floor(seconds / 60);
    const remainingSeconds = seconds % 60;

    return (
        String(minutes).padStart(2, "0") +
        ":" +
        String(remainingSeconds).padStart(2, "0")
    );
}


// --------------------------------------------------
// AUTHENTICATION
// --------------------------------------------------

function setAuthMode(mode) {
    authMode = mode;

    clearAuthError();

    if (loginTab) {
        loginTab.classList.toggle(
            "active",
            mode === "login"
        );
    }

    if (registerTab) {
        registerTab.classList.toggle(
            "active",
            mode === "register"
        );
    }

    setText(
        authSubmit,
        mode === "login" ? "Sign in" : "Create account"
    );

    if (passwordInput) {
        passwordInput.autocomplete =
            mode === "login" ? "current-password" : "new-password";
    }
}

async function apiRequest(url, options = {}) {
    const response = await fetch(url, {
        credentials: "same-origin",
        ...options,
        headers: {
            "Content-Type": "application/json",
            ...(options.headers || {})
        }
    });

    let data = {};

    try {
        data = await response.json();
    } catch {
        data = {};
    }

    if (!response.ok) {
        throw new Error(
            data.detail || data.message || "Something went wrong."
        );
    }

    return data;
}

async function submitAuthentication(event) {
    event.preventDefault();

    clearAuthError();

    const username = usernameInput.value.trim();
    const password = passwordInput.value;

    if (!username || !password) {
        showAuthError("Enter your username and password.");
        return;
    }

    authSubmit.disabled = true;
    setText(authSubmit, "Please wait...");

    try {
        const endpoint =
            authMode === "login"
                ? "/api/login"
                : "/api/register";

        const result = await apiRequest(endpoint, {
            method: "POST",
            body: JSON.stringify({
                username,
                password
            })
        });

        currentUser = result.username;

        await enterChat();

    } catch (error) {
        showAuthError(error.message);

    } finally {
        authSubmit.disabled = false;

        setText(
            authSubmit,
            authMode === "login" ? "Sign in" : "Create account"
        );
    }
}

async function checkExistingSession() {
    try {
        const result = await apiRequest("/api/me");

        if (result.authenticated) {
            currentUser = result.username;
            await enterChat();
        }

    } catch (error) {
        console.error("Session check failed:", error);
    }
}

async function logout() {
    manuallyDisconnected = true;

    clearTimeout(reconnectTimer);

    if (callPartner) {
        sendCallSignal("end");
    }

    cleanupCall();

    if (socket) {
        socket.close();
        socket = null;
    }

    try {
        await apiRequest("/api/logout", {
            method: "POST",
            body: JSON.stringify({})
        });

    } catch (error) {
        console.error("Logout error:", error);

    } finally {
        currentUser = null;
        onlineUsers = [];

        hideElement(chatView);
        showElement(authView);

        setConnectionStatus("Disconnected");

        if (messagesContainer) {
            messagesContainer.replaceChildren();
        }

        if (peopleContainer) {
            peopleContainer.replaceChildren();
        }
    }
}


// --------------------------------------------------
// ENTER CHAT
// --------------------------------------------------

async function enterChat() {
    hideElement(authView);
    showElement(chatView);

    setText(currentUserElement, currentUser);

    clearChatError();

    manuallyDisconnected = false;

    connectWebSocket();
}


// --------------------------------------------------
// WEBSOCKET CONNECTION
// --------------------------------------------------

function connectWebSocket() {
    if (!currentUser || manuallyDisconnected) {
        return;
    }

    if (
        socket &&
        (
            socket.readyState === WebSocket.OPEN ||
            socket.readyState === WebSocket.CONNECTING
        )
    ) {
        return;
    }

    const protocol =
        window.location.protocol === "https:" ? "wss:" : "ws:";

    const wsUrl =
        `${protocol}//${window.location.host}/ws`;

    setConnectionStatus("Connecting...");

    socket = new WebSocket(wsUrl);

    socket.onopen = () => {
        clearTimeout(reconnectTimer);
        setConnectionStatus("Connected", true);
    };

    socket.onmessage = (event) => {
        let data;

        try {
            data = JSON.parse(event.data);
        } catch {
            console.error("Invalid server message:", event.data);
            return;
        }

        handleSocketMessage(data);
    };

    socket.onerror = (error) => {
        console.error("WebSocket error:", error);
        setConnectionStatus("Connection problem");
    };

    socket.onclose = (event) => {
        setConnectionStatus("Disconnected");

        cleanupCall();

        if (event.code === 4401) {
            showChatError("Your session has expired. Please sign in again.");
            return;
        }

        if (event.code === 4409) {
            showChatError(
                "This account is already connected in another browser."
            );
            return;
        }

        if (!manuallyDisconnected && currentUser) {
            setConnectionStatus("Reconnecting...");

            reconnectTimer = setTimeout(() => {
                connectWebSocket();
            }, 3000);
        }
    };
}


// --------------------------------------------------
// INCOMING SERVER MESSAGES
// --------------------------------------------------

function handleSocketMessage(data) {
    switch (data.type) {

        case "welcome":
            setConnectionStatus("Connected", true);
            break;

        case "system":
            addSystemMessage(data.message);
            break;

        case "chat":
            addChatMessage(
                data.username,
                data.message
            );
            break;

        case "users":
            renderUsers(data.users || []);
            break;

        case "error":
            showChatError(data.message);
            break;

        case "call_error":
            showChatError(data.message);
            break;

        case "call_signal":
            handleCallSignal(data);
            break;

        default:
            console.warn("Unknown server message:", data);
    }
}


// --------------------------------------------------
// CHAT MESSAGES
// --------------------------------------------------

function addSystemMessage(message) {
    if (!messagesContainer) return;

    const item = document.createElement("div");
    item.className = "system-message";
    item.textContent = message;

    messagesContainer.appendChild(item);
    scrollMessagesToBottom();
}

function addChatMessage(username, message) {
    if (!messagesContainer) return;

    const item = document.createElement("div");

    const ownMessage = username === currentUser;

    item.className = ownMessage
        ? "message own-message"
        : "message other-message";

    const sender = document.createElement("div");
    sender.className = "message-sender";
    sender.textContent = ownMessage ? "You" : username;

    const content = document.createElement("div");
    content.className = "message-content";
    content.textContent = message;

    item.appendChild(sender);
    item.appendChild(content);

    messagesContainer.appendChild(item);

    scrollMessagesToBottom();
}

function scrollMessagesToBottom() {
    if (messagesContainer) {
        messagesContainer.scrollTop =
            messagesContainer.scrollHeight;
    }
}

function submitChatMessage(event) {
    event.preventDefault();

    clearChatError();

    const message = messageInput.value.trim();

    if (!message) return;

    if (message.length > 2000) {
        showChatError("Messages cannot exceed 2000 characters.");
        return;
    }

    const sent = sendSocketMessage({
        type: "chat",
        message
    });

    if (sent) {
        messageInput.value = "";
        messageInput.focus();
    } else {
        showChatError("You are not connected to the chat server.");
    }
}


// --------------------------------------------------
// ONLINE USERS
// --------------------------------------------------

function renderUsers(users) {
    onlineUsers = users.filter(
        (name) => name !== currentUser
    );

    setText(
        onlineCount,
        String(users.length)
    );

    if (!peopleContainer) return;

    peopleContainer.replaceChildren();

    if (onlineUsers.length === 0) {
        const empty = document.createElement("div");
        empty.className = "empty-people";
        empty.textContent = "No other users online";

        peopleContainer.appendChild(empty);
        return;
    }

    onlineUsers.forEach((username) => {
        const person = document.createElement("div");
        person.className = "person-item";

        const details = document.createElement("div");
        details.className = "person-details";

        const avatar = document.createElement("div");
        avatar.className = "person-avatar";
        avatar.textContent = username.charAt(0).toUpperCase();

        const name = document.createElement("span");
        name.className = "person-name";
        name.textContent = username;

        const status = document.createElement("span");
        status.className = "person-status";
        status.textContent = "Online";

        const callButton = document.createElement("button");
        callButton.type = "button";
        callButton.className = "person-call-button";
        callButton.textContent = "Call";
        callButton.title = `Call ${username}`;

        callButton.addEventListener("click", () => {
            startCall(username);
        });

        details.appendChild(avatar);
        details.appendChild(name);
        details.appendChild(status);

        person.appendChild(details);
        person.appendChild(callButton);

        peopleContainer.appendChild(person);
    });
}


// --------------------------------------------------
// MICROPHONE ACCESS
// --------------------------------------------------

async function getMicrophone() {
    if (!navigator.mediaDevices ||
        !navigator.mediaDevices.getUserMedia) {
        throw new Error(
            "Your browser does not support microphone access."
        );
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


// --------------------------------------------------
// CREATE PEER CONNECTION
// --------------------------------------------------

function createPeerConnection() {
    if (peerConnection) {
        peerConnection.close();
    }

    peerConnection = new RTCPeerConnection(rtcConfiguration);

    iceQueue = [];

    if (localStream) {
        localStream.getTracks().forEach((track) => {
            peerConnection.addTrack(track, localStream);
        });
    }

    peerConnection.onicecandidate = (event) => {
        if (event.candidate) {
            sendCallSignal("ice", {
                candidate: event.candidate
            });
        }
    };

    peerConnection.ontrack = (event) => {
        if (remoteAudio) {
            remoteAudio.srcObject = event.streams[0];

            remoteAudio.play().catch((error) => {
                console.warn("Audio playback requires interaction:", error);
            });
        }
    };

    peerConnection.onconnectionstatechange = () => {
        if (!peerConnection) return;

        const state = peerConnection.connectionState;

        if (state === "connected") {
            onCallConnected();
        }

        if (state === "connecting") {
            setCallState("connecting", "Connecting...");
        }

        if (state === "disconnected") {
            setCallState(
                "disconnected",
                "Connection interrupted..."
            );
        }

        if (state === "failed") {
            showChatError(
                "The audio connection failed. Check your network and try again."
            );

            endCall("end", false);
        }

        if (state === "closed") {
            console.log("Peer connection closed.");
        }
    };

    return peerConnection;
}


// --------------------------------------------------
// OUTGOING CALL
// --------------------------------------------------

async function startCall(targetUsername) {
    clearChatError();

    if (!targetUsername || targetUsername === currentUser) {
        return;
    }

    if (callState !== "idle") {
        showChatError("Finish your current call before starting another.");
        return;
    }

    if (!socket || socket.readyState !== WebSocket.OPEN) {
        showChatError("You are not connected to the server.");
        return;
    }

    callPartner = targetUsername;

    try {
        setCallState("calling", `Calling ${targetUsername}...`);
        setText(callPartnerElement, targetUsername);

        showElement(callPanel);
        hideElement(incomingCallPanel);

        if (cancelCallButton) {
            showElement(cancelCallButton);
        }

        if (endCallButton) {
            hideElement(endCallButton);
        }

        localStream = await getMicrophone();

        // The user may have cancelled while permission
        // was being requested.
        if (callState !== "calling" || !callPartner) {
            localStream.getTracks().forEach((track) => track.stop());
            localStream = null;
            return;
        }

        createPeerConnection();

        const offer = await peerConnection.createOffer();

        await peerConnection.setLocalDescription(offer);

        const sent = sendCallSignal("offer", {
            sdp: peerConnection.localDescription
        });

        if (!sent) {
            throw new Error("Could not send the call request.");
        }

    } catch (error) {
        console.error("Outgoing call error:", error);

        showChatError(
            error.message || "Unable to start the call."
        );

        endCall("end", false);
    }
}


// --------------------------------------------------
// INCOMING CALL
// --------------------------------------------------

function showIncomingCall(caller) {
    if (callState !== "idle") {
        sendSocketMessage({
            type: "call_signal",
            to: caller,
            signal: "reject",
            data: {}
        });

        return;
    }

    callPartner = caller;

    showElement(incomingCallPanel);
    hideElement(callPanel);

    setText(incomingCaller, caller);

    setCallState("ringing", `Incoming call from ${caller}`);

    if (callAvatarElement) {
        callAvatarElement.textContent =
            caller.charAt(0).toUpperCase();
    }
}


// --------------------------------------------------
// ACCEPT INCOMING CALL
// --------------------------------------------------

async function acceptCall() {
    if (!pendingOffer || !callPartner) {
        return;
    }

    const offer = pendingOffer;

    try {
        setCallState("connecting", "Connecting...");

        hideElement(incomingCallPanel);
        showElement(callPanel);

        setText(callPartnerElement, callPartner);

        if (acceptCallButton) {
            acceptCallButton.disabled = true;
        }

        if (rejectCallButton) {
            rejectCallButton.disabled = true;
        }

        localStream = await getMicrophone();

        if (callState !== "connecting" || !callPartner) {
            return;
        }

        createPeerConnection();

        await peerConnection.setRemoteDescription(
            new RTCSessionDescription(offer)
        );

        await flushIceQueue();

        const answer = await peerConnection.createAnswer();

        await peerConnection.setLocalDescription(answer);

        const sent = sendCallSignal("answer", {
            sdp: peerConnection.localDescription
        });

        if (!sent) {
            throw new Error("Could not send your call response.");
        }

        pendingOffer = null;

        if (endCallButton) {
            showElement(endCallButton);
        }

    } catch (error) {
        console.error("Accept call error:", error);

        showChatError(
            error.message || "Unable to accept the call."
        );

        endCall("end", true);

    } finally {
        if (acceptCallButton) {
            acceptCallButton.disabled = false;
        }

        if (rejectCallButton) {
            rejectCallButton.disabled = false;
        }
    }
}


// --------------------------------------------------
// REJECT INCOMING CALL
// --------------------------------------------------

function rejectCall() {
    if (!callPartner) return;

    sendCallSignal("reject");

    cleanupCall();
}


// --------------------------------------------------
// HANDLE CALL SIGNALS
// --------------------------------------------------

async function handleCallSignal(data) {
    const signal = data.signal;
    const sender = data.from;
    const signalData = data.data || {};

    try {

        // ------------------------------------------
        // NEW INCOMING OFFER
        // ------------------------------------------

        if (signal === "offer") {

            if (callState !== "idle") {
                sendSocketMessage({
                    type: "call_signal",
                    to: sender,
                    signal: "reject",
                    data: {}
                });

                return;
            }

            if (!signalData.sdp) {
                console.error("Incoming offer has no SDP.");
                return;
            }

            pendingOffer = signalData.sdp;

            showIncomingCall(sender);

            return;
        }

        // Ignore unrelated signals.
        if (sender !== callPartner) {
            return;
        }

        // ------------------------------------------
        // ANSWER RECEIVED
        // ------------------------------------------

        if (signal === "answer") {

            if (!peerConnection || !signalData.sdp) {
                return;
            }

            await peerConnection.setRemoteDescription(
                new RTCSessionDescription(signalData.sdp)
            );

            await flushIceQueue();

            setCallState("connecting", "Connecting...");
            return;
        }

        // ------------------------------------------
        // ICE CANDIDATE RECEIVED
        // ------------------------------------------

        if (signal === "ice") {

            if (!signalData.candidate) {
                return;
            }

            const candidate = new RTCIceCandidate(
                signalData.candidate
            );

            if (
                peerConnection &&
                peerConnection.remoteDescription
            ) {
                await peerConnection.addIceCandidate(candidate);

            } else {
                iceQueue.push(candidate);
            }

            return;
        }

        // ------------------------------------------
        // CALL STATE UPDATE
        // ------------------------------------------

        if (signal === "state") {

            const state = signalData.state;

            if (state === "ringing") {
                setCallState(
                    "ringing",
                    `Ringing ${callPartner}...`
                );
            }

            if (state === "connecting") {
                setCallState(
                    "connecting",
                    "Connecting..."
                );
            }

            if (state === "connected") {
                onCallConnected(false);
            }

            if (state === "ended") {
                cleanupCall();
            }

            return;
        }

        // ------------------------------------------
        // CALL REJECTED
        // ------------------------------------------

        if (signal === "reject") {
            showChatError(
                `${sender} declined your call.`
            );

            cleanupCall();
            return;
        }

        // ------------------------------------------
        // CALL CANCELLED
        // ------------------------------------------

        if (signal === "cancel") {
            addSystemMessage(
                `${sender} cancelled the call.`
            );

            cleanupCall();
            return;
        }

        // ------------------------------------------
        // CALL ENDED
        // ------------------------------------------

        if (signal === "end") {
            addSystemMessage(
                `${sender} ended the call.`
            );

            cleanupCall();
            return;
        }

    } catch (error) {
        console.error("Call signalling error:", error);

        showChatError(
            "A problem occurred while connecting the call."
        );

        endCall("end", true);
    }
}


// --------------------------------------------------
// PROCESS QUEUED ICE CANDIDATES
// --------------------------------------------------

async function flushIceQueue() {
    if (
        !peerConnection ||
        !peerConnection.remoteDescription
    ) {
        return;
    }

    while (iceQueue.length > 0) {
        const candidate = iceQueue.shift();

        try {
            await peerConnection.addIceCandidate(candidate);

        } catch (error) {
            console.error("ICE candidate error:", error);
        }
    }
}


// --------------------------------------------------
// CONNECTED CALL
// --------------------------------------------------

function onCallConnected(notifyPartner = true) {
    if (callState === "connected") {
        return;
    }

    setCallState("connected", "Connected");

    callStartedAt = Date.now();

    if (notifyPartner) {
        sendCallSignal("state", {
            state: "connected"
        });
    }

    if (cancelCallButton) {
        hideElement(cancelCallButton);
    }

    if (endCallButton) {
        showElement(endCallButton);
    }

    startCallDuration();
}


// --------------------------------------------------
// CALL DURATION
// --------------------------------------------------

function startCallDuration() {
    stopCallDuration();

    callStartedAt = Date.now();

    const update = () => {
        if (!callStartedAt) return;

        const seconds = Math.floor(
            (Date.now() - callStartedAt) / 1000
        );

        setText(
            callDurationElement,
            formatDuration(seconds)
        );
    };

    update();

    callDurationTimer = setInterval(update, 1000);
}

function stopCallDuration() {
    if (callDurationTimer) {
        clearInterval(callDurationTimer);
        callDurationTimer = null;
    }

    callStartedAt = null;

    setText(callDurationElement, "00:00");
}


// --------------------------------------------------
// MUTE AND UNMUTE
// --------------------------------------------------

function toggleMute() {
    if (!localStream) return;

    isMuted = !isMuted;

    localStream.getAudioTracks().forEach((track) => {
        track.enabled = !isMuted;
    });

    if (muteCallButton) {
        muteCallButton.textContent =
            isMuted ? "Unmute" : "Mute";

        muteCallButton.classList.toggle(
            "muted",
            isMuted
        );

        muteCallButton.setAttribute(
            "aria-pressed",
            String(isMuted)
        );
    }
}


// --------------------------------------------------
// END, CANCEL OR REJECT CALL
// --------------------------------------------------

function endCall(signal = "end", notifyPartner = true) {
    if (notifyPartner && callPartner) {
        sendCallSignal(signal);
    }

    cleanupCall();
}


// --------------------------------------------------
// CLEAN UP CALL RESOURCES
// --------------------------------------------------

function cleanupCall() {

    stopCallDuration();

    if (peerConnection) {
        peerConnection.ontrack = null;
        peerConnection.onicecandidate = null;
        peerConnection.onconnectionstatechange = null;

        peerConnection.close();
        peerConnection = null;
    }

    if (localStream) {
        localStream.getTracks().forEach((track) => {
            track.stop();
        });

        localStream = null;
    }

    if (remoteAudio) {
        remoteAudio.pause();
        remoteAudio.srcObject = null;
    }

    pendingOffer = null;
    iceQueue = [];

    callPartner = null;
    isMuted = false;

    setCallState("idle", "No active call");

    hideElement(callPanel);
    hideElement(incomingCallPanel);

    if (muteCallButton) {
        muteCallButton.textContent = "Mute";
        muteCallButton.classList.remove("muted");
        muteCallButton.setAttribute("aria-pressed", "false");
    }

    if (acceptCallButton) {
        acceptCallButton.disabled = false;
    }

    if (rejectCallButton) {
        rejectCallButton.disabled = false;
    }

    if (endCallButton) {
        showElement(endCallButton);
    }

    if (cancelCallButton) {
        hideElement(cancelCallButton);
    }

    setText(callPartnerElement, "");
    setText(callDurationElement, "00:00");
}


// --------------------------------------------------
// EVENT LISTENERS
// --------------------------------------------------

if (loginTab) {
    loginTab.addEventListener("click", () => {
        setAuthMode("login");
    });
}

if (registerTab) {
    registerTab.addEventListener("click", () => {
        setAuthMode("register");
    });
}

if (authForm) {
    authForm.addEventListener(
        "submit",
        submitAuthentication
    );
}

if (logoutButton) {
    logoutButton.addEventListener("click", logout);
}

if (messageForm) {
    messageForm.addEventListener(
        "submit",
        submitChatMessage
    );
}

if (acceptCallButton) {
    acceptCallButton.addEventListener(
        "click",
        acceptCall
    );
}

if (rejectCallButton) {
    rejectCallButton.addEventListener(
        "click",
        rejectCall
    );
}

if (endCallButton) {
    endCallButton.addEventListener("click", () => {
        endCall("end", true);
    });
}

if (cancelCallButton) {
    cancelCallButton.addEventListener("click", () => {
        endCall("cancel", true);
    });
}

if (muteCallButton) {
    muteCallButton.addEventListener(
        "click",
        toggleMute
    );
}


// --------------------------------------------------
// INITIALIZE APPLICATION
// --------------------------------------------------

setAuthMode("login");

hideElement(callPanel);
hideElement(incomingCallPanel);

checkExistingSession();
