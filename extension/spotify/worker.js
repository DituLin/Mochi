// Only Spotify top-level documents registered by this extension may reply.
const pages = new Map();
let host = null;
let pending = null;
let retry;
const origin = "https://open.spotify.com";

function finish(code, fields = {}) {
  if (!pending) return;
  const job = pending;
  pending = null;
  clearTimeout(job.timer);
  host?.postMessage({id: job.id, code, ...fields});
}
function connectHost() {
  if (host || !pages.size) return;
  clearTimeout(retry);
  const port = chrome.runtime.connectNative("home.mochi.spotify");
  host = port;
  port.onDisconnect.addListener(() => {
    void chrome.runtime.lastError;
    host = null;
    finish("offline");
    retry = setTimeout(connectHost, 5000);
  });
  port.onMessage.addListener(msg => {
    if (!/^[a-f0-9]{32}$/.test(msg?.id)) return;
    const reply = code => port.postMessage({id:msg.id, code});
    const players = [...pages.values()].filter(p => p.standalone);
    const candidates = players.length ? players : [...pages.values()];
    if (msg.op === "probe") {
      port.postMessage({id:msg.id, code:"ready", pages:pages.size, players:players.length});
      return;
    }
    if (pending) return reply("busy");
    if (candidates.length !== 1) return reply(candidates.length ? "ambiguous" : "offline");
    if (!["play","inspect"].includes(msg.op) || !validString(msg.title,100)
         || !validString(msg.artist,80) || (msg.op==="play" && !msg.title.trim())) return reply("invalid");
    const page = candidates[0];
    const deadline = Date.now()+24000;
    pending = {...msg, track:"", album:"", tab:page.tab, deadline, clicked:false, hops:0,
               timer:setTimeout(() => finish("timeout"),24000)};
    sendJob(page);
  });
}
function validString(value,n) {
  return typeof value === "string" && value.length <= n && !/[\x00-\x1f]/.test(value);
}
function sendJob(page) {
  const j = pending;
  if (!j || j.tab !== page.tab || Date.now() >= j.deadline) return;
  page.port.postMessage({id:j.id, title:j.title, artist:j.artist, track:j.track, album:j.album,
                         deadline:j.deadline, op:j.clicked ? "verify" : j.op});
}
chrome.runtime.onConnect.addListener(port => {
  const sender = port.sender;
  if (port.name !== "player" || sender?.id !== chrome.runtime.id || sender.frameId !== 0
      || sender.origin !== origin || !sender.url?.startsWith(origin+"/") || !sender.tab) {
    port.disconnect();
    return;
  }
  const tab = sender.tab.id;
  const page = {port, tab, standalone:false};
  port.onDisconnect.addListener(() => {
    void chrome.runtime.lastError; // Navigation can move the old page to the back/forward cache.
    if (pages.get(tab) === page) pages.delete(tab);
  });
  port.onMessage.addListener(m => {
    if (m?.type === "ready") {
      page.standalone = m.standalone === true;
      pages.set(tab,page);
      connectHost();
      sendJob(page);
      return;
    }
    const job = pending;
    if (!job || job.tab !== tab || pages.get(tab)!==page || m.id !== job.id) return;
    if (m.type === "navigate" && !job.clicked && job.op !== "inspect") {
      if (++job.hops > 2) return finish("navigation");
      const target = "/search/"+encodeURIComponent((job.title+" "+job.artist).trim())+"/tracks";
      port.postMessage({id:job.id, go:target, deadline:job.deadline});
    } else if (m.type === "select" && !job.clicked && job.op !== "inspect"
               && (m.track || m.album) && [m.track,m.album].every(id=>id==="" || /^[A-Za-z0-9]{22}$/.test(id))
               && validString(m.artist,100) && m.artist) {
      // Commit the selected ID before one click. Reconnection can only verify it.
      job.clicked = true;
      job.track = m.track;
      job.album = m.album;
      job.artist = m.artist;
      port.postMessage({id:job.id, click:m.track || m.album, deadline:job.deadline});
    } else if (m.type === "result" && validString(m.code,32)) {
      const fields = {track:/^[A-Za-z0-9]{22}$/.test(m.track) ? m.track : "",
                      album:/^[A-Za-z0-9]{22}$/.test(m.album) ? m.album : "",
                      playing:m.playing === true, title:validString(m.title,120) ? m.title : "",
                      artist:validString(m.artist,100) ? m.artist : ""};
      if (m.code==="playing") {
        if (!job.clicked || !fields.playing || !fields.artist || !fields.title ||
            (fields.track && job.track ? fields.track!==job.track :
              !fields.album || fields.album!==job.album)) return finish("unverified");
        fields.selected = job.track;
        fields.selectedAlbum = job.album;
      }
      finish(m.code,fields);
    }
  });
});
