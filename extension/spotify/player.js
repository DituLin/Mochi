(() => {
  if (window !== window.top || location.origin !== "https://open.spotify.com") return;
  const $ = (s, root=document) => root.querySelector(s);
  const all = (s, root=document) => Array.from(root.querySelectorAll(s));
  const title = el => (el?.textContent || "").trim().slice(0,120);
  const key = s => s.normalize("NFKC").toLowerCase().replace(/[^\p{L}\p{N}]+/gu,"");
  const trackID = href => {
    if (!href) return "";
    const url = new URL(href,location.href);
    if (url.origin!==location.origin) return "";
    return url.pathname.match(/\/track\/([a-zA-Z0-9]{22})(?:\/|$)/)?.[1] ||
      url.searchParams.get("highlight")?.match(/^spotify:track:([a-zA-Z0-9]{22})$/)?.[1] || "";
  };
  function albumID(root) {
    const href = root && $('a[href*="/album/"]',root)?.href;
    if (!href) return "";
    const url = new URL(href,location.href);
    return url.origin===location.origin ? url.pathname.match(/\/album\/([a-zA-Z0-9]{22})(?:\/|$)/)?.[1] || "" : "";
  }
  function state() {
    const bar = $('[data-testid="now-playing-widget"]') || $('[data-testid="now-playing-bar"]');
    // Album links may identify the playing song in the highlight parameter.
    const song = bar && ($('a[href*="/track/"]',bar) || $('[data-testid="context-item-link"],a[href*="/album/"]',bar));
    const toggle = $('[data-testid="control-button-playpause"]');
    const label = toggle?.getAttribute("aria-label") || "";
    return {track:trackID(song?.href), album:albumID(bar), title:title(song), artist:bar ? title($('a[href*="/artist/"]',bar)) : "",
            playing:/^(pause|暂停|暫停)/i.test(label)};
  }
  function button(root) {
    if (!root) return null;
    return $('[data-testid="play-button"]',root) ||
      all('button[aria-label]',root).find(b => /^(play\b|播放)/i.test(b.getAttribute("aria-label")));
  }
  function find(job) {
    const main = $('main, [role="main"]');
    if (!main) return {};
    const rows = all('[data-testid="tracklist-row"],[role="row"]',main);

    for (const row of rows) {
      const link = $('a[href*="/track/"]',row);
      const track = trackID(link?.href);
      const artist = title($('a[href*="/artist/"]',row));
      if (!artist || (job.artist && key(artist)!==key(job.artist))) continue;
      const album = albumID(row);
      const play = button(row);
      if (!play || !(track || album)) continue;
      // Some layouts have plain text instead of track links. Match the entire
      // localized button label, including the artist from this row.
      const label = key(play.getAttribute("aria-label")||"");
      const exact = link ? key(title(link))===key(job.title) :
        ["播放"+artist+"的"+job.title, "Play "+job.title+" by "+artist]
          .some(text => key(text)===label);
      if (exact) return {track,album,artist,play};
    }
    return {};
  }
  function matches(s, expected) {
    const same = s.track && expected.track ? s.track===expected.track :
      s.album && s.album===expected.album;
    return s.playing && same && key(s.title)===key(job.title) && key(s.artist)===key(expected.artist);
  }
  let port, job, candidate, timer;
  function post(m) { if (port && job) port.postMessage({...m,id:job.id}); }
  function finish(code, details={}) {
    post({type:"result",code,...details});
    clearTimeout(timer);
    job = candidate = null;
  }
  function tick() {
    if (!job) return;
    const s = state();
    if (job.op==="inspect") return finish("inspect",s);
    if (job.op==="verify" && matches(s,job)) return finish("playing",s);
    if (Date.now() >= job.deadline-1200) return finish(job.op==="verify" ? "unverified" : "not_found",s);
    if (job.op==="play") {
      const item = find(job);
      if (item.play && !item.play.disabled && item.play.getAttribute("aria-disabled")!=="true") {
        candidate = item;
        job.op = "selecting";
        post({type:"select",track:item.track,album:item.album,artist:item.artist});
      }
    }
    timer = setTimeout(tick,300);
  }
  function receive(msg) {
    if (msg.deadline <= Date.now()) return;
    if (msg.go) {
      if (job?.id===msg.id && /^\/search\/[^/]+\/tracks$/.test(msg.go)) {
        location.assign(msg.go);
      }
      return;
    }
    if (msg.click) {
      if (job?.id!==msg.id || job.op!=="selecting" || !candidate || (candidate.track || candidate.album)!==msg.click) return;
      const b = candidate.play;
      const s = state();
      if (matches(s,candidate)) return finish("playing",s);
      if (!b.isConnected || b.disabled || b.getAttribute("aria-disabled")==="true" ||
          /^(pause|暂停|暫停)/i.test(b.getAttribute("aria-label")||"") ||
          find(job).play!==b || find(job).album!==candidate.album || find(job).track!==candidate.track) return finish("changed");
      job.op="verify";
      job.track=candidate.track;
      job.album=candidate.album;
      job.artist=candidate.artist;
      b.click();
      return;
    }
    clearTimeout(timer);
    job = msg;
    if (job.op==="play") {
      const path = location.pathname.replace(/^\/intl-[^/]+/,"").replace(/\/$/,"");
      const target = "/search/"+encodeURIComponent((job.title+" "+job.artist).trim())+"/tracks";
      if (decodeURIComponent(path)!==decodeURIComponent(target)) {
        post({type:"navigate"});
        return;
      }
    }
    tick();
  }
  function connect() {
    if (!chrome.runtime?.id) return;
    port = chrome.runtime.connect({name:"player"});
    port.onMessage.addListener(receive);
    port.onDisconnect.addListener(() => {
      void chrome.runtime.lastError;
      clearTimeout(timer);
      job = candidate = port = null;
      if (chrome.runtime?.id) setTimeout(connect,2000);
    });
    port.postMessage({type:"ready",standalone:matchMedia("(display-mode: standalone)").matches});
  }
  connect();
})();
