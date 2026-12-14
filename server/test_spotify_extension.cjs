// Offline Spotify fixtures. Never access a browser profile or send a real command.
const test = require("node:test");
const assert = require("node:assert/strict");
const vm = require("node:vm");
const fs = require("node:fs");
const path = require("node:path");
const source = name => fs.readFileSync(path.resolve(__dirname,"../extension/spotify",name+".js"),"utf8");
const origin = "https://open.spotify.com";
const album = "a".repeat(22);
const id = "b".repeat(32);
const artist = "Super Simple Songs";
const request = {id,op:"play",title:"Bingo",artist,deadline:Date.now()+24000};
function channel() {
  const out = [];
  return {out,postMessage:m=>out.push(m),onMessage:{addListener(fn){this.send=fn;}},
    onDisconnect:{addListener(fn){this.send=fn;}},disconnect(){this.closed=true;}};
}

test("worker rejects other origins, prefers PWA and does not click again after navigation",()=>{
  const host=channel();
  const runtime={id:"mock",onConnect:{addListener(fn){this.accept=fn;}},connectNative:()=>host};
  vm.runInNewContext(source("worker"),{chrome:{runtime},setTimeout:()=>1,clearTimeout(){}});
  function page(tab, standalone, site=origin) {
    const port=channel();
    port.name="player";
    port.sender={id:"mock",frameId:0,origin:site,url:site+"/",tab:{id:tab}};
    runtime.onConnect.accept(port);
    if (!port.closed) port.onMessage.send({type:"ready",standalone});
    return port;
  }
  assert.equal(page(0,true,"https://example.com").closed,true);
  const tab=page(1,false), app=page(2,true);
  host.onMessage.send(request);
  assert.equal(tab.out.length,0);
  assert.equal(app.out[0].op,"play");
  app.onMessage.send({id,type:"navigate"});
  assert.equal(app.out.at(-1).go,"/search/Bingo%20Super%20Simple%20Songs/tracks");
  app.onDisconnect.send();
  const results=page(2,true);
  const selection={id,type:"select",track:"",album,artist};
  results.onMessage.send(selection);
  results.onMessage.send(selection);
  assert.equal(results.out.filter(x=>x.click).length,1);
  const restored=page(2,true);
  assert.equal(restored.out[0].op,"verify");
  restored.onMessage.send({id,type:"result",code:"playing",title:"Bingo",artist,playing:true,album:"c".repeat(22)});
  assert.equal(host.out.at(-1).code,"unverified");
  page(3,true);
  host.onMessage.send(request);
  assert.equal(host.out.at(-1).code,"ambiguous");
});

function fixture(playedTitle="Bingo", changed=false) {
  const port=channel(), clicks=[];
  const window={}; window.top=window;
  let next;
  const albumLink={href:origin+"/album/"+album};
  const artistLink={textContent:artist};
  function row(name) {
    const button={isConnected:true,getAttribute:k=>k==="aria-label"?"播放 "+artist+" 的 "+name:null,
      click:()=>clicks.push(name)};
    return {querySelector:q=>q.includes('play-button')?button:q.includes('/artist/')?artistLink:
      q.includes('/album/')?albumLink:null};
  }
  const rows=[row("Bingo (Sing-Along) - Instrumental"),row("Bingo")];
  const main={querySelectorAll:()=>rows};
  const widget={querySelector:q=>q.includes('/artist/')?artistLink:q.includes('/album/')?
      {...albumLink,textContent:playedTitle}:null};
  const document={querySelector:q=>q.includes('now-playing-widget')?widget:q.includes('control-button')?
    {getAttribute:()=>clicks.length?"暂停":"播放"}:q.includes('main')?main:null};
  const location={origin,href:origin+"/",pathname:"/search/Bingo%20Super%20Simple%20Songs/tracks"};
  vm.runInNewContext(source("player"),{window,location,document,URL,matchMedia:()=>({matches:true}),
    chrome:{runtime:{id:"mock",connect:()=>port}},setTimeout:fn=>{next=fn;},clearTimeout(){}});
  port.onMessage.send({...request});
  assert.equal(port.out.at(-1).type,"select");
  if (changed) rows[1]=row("Bingo");
  port.onMessage.send({id,click:album,deadline:request.deadline});
  next();
  return {clicks,result:port.out.at(-1)};
}
test("plain text track rows skip the instrumental and verify album metadata",()=>{
  const {clicks,result}=fixture();
  assert.deepEqual(clicks,["Bingo"]);
  assert.equal(result.code,"playing");
  assert.equal(result.album,album);
});
test("an instrumental playback receipt cannot confirm the requested version",()=>{
  assert.notEqual(fixture("Bingo - Instrumental").result.code,"playing");
});
test("a replaced button cancels playback",()=>{
  const {clicks,result}=fixture("Bingo",true);
  assert.equal(result.code,"changed");
  assert.deepEqual(clicks,[]);
});
