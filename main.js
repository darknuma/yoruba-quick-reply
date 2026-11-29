import {waitForEvenAppBridge, OsEventTypeList as Event, EventSourceType} from '@evenrealities/even_hub_sdk';
import {tiles, rasterize} from './display.js';
import {Conversation, incoming, intended, mistaken} from './flow.js';
const el = id => document.getElementById(id);
let chat = new Conversation(), bridge, chunks = [], timer, busy = false;
let reviewedOnGlasses = '';
let audioBytes = 0;
let displayQueue = Promise.resolve();
const identity = {containerID:1, containerName:'reply'};
const live = () => el('mode').value === 'live';
const telegram = () => el('chat').value === 'telegram';
const params = new URLSearchParams(location.search);
if (params.get('input') === 'live') el('mode').value = 'live';
if (params.get('chat') === 'telegram') el('chat').value = 'telegram';
const localMessage = {id:null, text:incoming, from:'Adé'};
const noMessage = {id:null, text:'', from:''};
let message = telegram() ? noMessage : localMessage;
let answeredId = null, telegramDown = false;
// Waiting = Telegram mode with nothing new to answer yet.
const waiting = () => telegram() && (message.id === null || message.id === answeredId);
const baseStatus = () => (bridge ? 'Even Hub connected · ' : '') + (telegram() ? 'Telegram bot chat' : 'Local test conversation');
let status = baseStatus();

// Incoming messages are truncated to fit; drafts under review are never truncated.
function fit(text) {
  const words = text.split(/\s+/).filter(Boolean);
  for (let n = words.length; n > 0; n--) {
    const pixels = rasterize(words.slice(0, n).join(' ') + (n < words.length ? '…' : ''));
    if (pixels) return pixels;
  }
  return rasterize(words.length ? '…' : '');
}

function paint() {
  const who = message.from || 'Telegram';
  const idle = waiting();
  const views = {
    inbox: idle
      ? ['Telegram · waiting', 'Waiting for a new message to your bot…', 'Message the bot from Telegram', 'Dictate reply']
      : [(telegram() ? 'Telegram · ' : 'Telegram test · ') + who, message.text, 'Tap to dictate', 'Dictate reply'],
    recording:[live()?'Listening':'Scripted dictation', live()?'Speak your reply…':'Rehearsing take '+chat.takes, 'Tap when finished', 'Finish dictation'],
    processing:['Transcribing', 'Preparing your draft…', '', 'Transcribing…'],
    review:['Review reply to '+who, chat.draft, 'Tap to send · Swipe down to dictate again', 'Confirm & send'],
    sent:[telegram() ? 'Sent on Telegram' : 'Sent to test chat', chat.reply, who + (telegram() ? ' · Telegram' : ' · Telegram test conversation'), 'Sent']
  };
  const [title,body,hint,action] = views[chat.phase];
  document.body.dataset.phase = chat.phase;
  for (const [id,value] of Object.entries({title,body,hint,primary:action,status})) el(id).textContent = value;
  el('chat-title').textContent = telegram() ? 'Telegram · ' + (message.from || 'waiting for a message') : 'Telegram test chat · Adé';
  el('incoming').textContent = message.text;
  el('incoming').hidden = !message.text;
  el('sent').hidden = !chat.reply;
  el('sent').textContent = chat.reply;
  el('mode').disabled = el('chat').disabled = chat.phase !== 'inbox' || busy;
  el('cue').hidden = live() || telegram();
  el('retry').hidden = chat.phase !== 'review';
  el('reset').hidden = !['review','sent'].includes(chat.phase);
  el('primary').disabled = busy || ['processing','sent'].includes(chat.phase) || (chat.phase === 'inbox' && idle);
  if (bridge) {
    const reviewing = chat.phase === 'review';
    const pixels = reviewing ? rasterize(body) : fit(body);
    reviewedOnGlasses = '';
    displayQueue = displayQueue.then(async () => {
      if (!await bridge.textContainerUpgrade({...identity,content:title})) throw Error('Glasses title update failed');
      if (!await bridge.textContainerUpgrade({containerID:2,containerName:'hint',content: pixels ? (hint || ' ') : 'Too long to review. Swipe down to dictate again.'})) throw Error('Glasses controls update failed');
      for (const [i,tile] of tiles.entries()) {
        const imageData = pixels?.[i] ?? new Uint8Array(tile.width*tile.height/2);
        const result = await bridge.updateImageRawData({containerID:tile.containerID,containerName:tile.containerName,imageData});
        if (result !== 'success') throw Error('Glasses text image failed: '+result);
      }
      if (reviewing && pixels && chat.phase === 'review' && chat.draft === body) reviewedOnGlasses = body;
    }).catch(e => {el('status').textContent = e.message;});
  }
}
async function record() {
  if (waiting() || !chat.record()) return;
  chunks = [];
  audioBytes = 0;
  if (live()) {
    if (!bridge || !await bridge.audioControl(true)) throw Error('Microphone unavailable. Open the Even Hub simulator with an audio input.');
    timer = setTimeout(() => act('finish'), 12000);
  }
}
async function finish() {
  if (!chat.stop()) return;
  clearTimeout(timer);
  paint();
  if (!live()) { chat.review(chat.takes === 1 ? mistaken : intended); return; }
  try {
    await bridge.audioControl(false);
    const audio = new Blob(chunks);
    if (!audio.size) throw Error('No audio received. Check the simulator input and try again.');
    const response = await fetch('/api/transcribe',{method:'POST',body:audio,signal:AbortSignal.timeout(120000)});
    if (!response.ok) throw Error('Speech service unavailable. Start asr.py and try again.');
    if (!chat.review((await response.json()).text)) throw Error('No words recognised. Try again.');
  } finally {chunks = [];}
}
async function send() {
  if (chat.phase !== 'review') return;
  if (telegram()) {
    let data = {}, response;
    try {
      response = await fetch('/api/telegram/send', {
        method:'POST', headers:{'Content-Type':'application/json'},
        body:JSON.stringify({text:chat.draft, reply_to:message.id}), signal:AbortSignal.timeout(20000)
      });
      data = await response.json().catch(() => ({}));
    } catch { throw Error('Delivery unconfirmed. Check the Telegram chat before continuing.'); }
    if (!response.ok || !data.ok) throw Error((data.error || 'Telegram send failed.') + ' Your draft is kept.');
    answeredId = message.id;
  }
  chat.confirm();
  status = baseStatus();
}
async function act(action) {
  if (busy) return;
  busy = true;
  try {
    if (action === 'record') await record();
    if (action === 'finish') await finish();
    if (action === 'send') await send();
    if (action === 'reset') {chat = new Conversation(); status = baseStatus();}
  } catch(e) {
    clearTimeout(timer);
    chunks = [];
    // A failed send keeps the reviewed draft; any other failure returns to the inbox.
    if (!['sent','review'].includes(chat.phase)) chat.phase = 'inbox';
    status = e.message;
  } finally {busy=false;paint();}
}
function tap() {
  return act(({inbox:'record',recording:'finish',review:'send'})[chat.phase]);
}
async function refreshTelegram() {
  if (!telegram() || busy || chat.phase !== 'inbox') return;
  try {
    const response = await fetch('/api/telegram/latest', {signal:AbortSignal.timeout(5000)});
    if (!response.ok) throw Error();
    const next = (await response.json()).message;
    // Never swap the message once a reply has started.
    if (!telegram() || busy || chat.phase !== 'inbox') return;
    const changed = next && next.id !== message.id;
    if (changed) message = next;
    if (telegramDown) {telegramDown = false; status = baseStatus();}
    if (changed || status === baseStatus()) paint();
  } catch {
    if (!telegramDown) {telegramDown = true; status = 'Telegram bridge unavailable. Start telegram_bridge.py.'; paint();}
  }
}
el('primary').onclick = tap;
el('retry').onclick = () => act('record');
el('reset').onclick = () => act('reset');
el('mode').onchange = paint;
el('chat').onchange = () => {
  message = telegram() ? noMessage : localMessage;
  telegramDown = false;
  status = baseStatus();
  paint();
  refreshTelegram();
};
paint();
refreshTelegram();
setInterval(refreshTelegram, 2000);
async function connect() {
  const device = await waitForEvenAppBridge();
  const result = await device.createStartUpPageContainer({containerTotalNum:5,imageObject:tiles,textObject:[{
    ...identity,xPosition:8,yPosition:8,width:560,height:54,isEventCapture:1,content:'Quick Reply'
  },{containerID:2,containerName:'hint',xPosition:8,yPosition:190,width:560,height:88,isEventCapture:0,content:' '
  }]});
  if (result !== 0) throw Error('Glasses display could not start ('+result+').');
  bridge = device;
  status = baseStatus();
  bridge.onEvenHubEvent(event => {
    if (event.audioEvent && chat.phase === 'recording' && live()) {
      const frame = Uint8Array.from(event.audioEvent.audioPcm);
      const remaining = 12 * 32000 - audioBytes;
      if (remaining > 0) {
        const part = frame.subarray(0,remaining);
        chunks.push(part);
        audioBytes += part.length;
      }
      if (audioBytes >= 12 * 32000) act('finish');
      return;
    }
    const gesture = event.textEvent || event.sysEvent;
    if (!gesture) return;
    // The simulator omits the zero-valued click enum on touch events.
    const touch = event.textEvent || [EventSourceType.TOUCH_EVENT_FROM_GLASSES_R,
      EventSourceType.TOUCH_EVENT_FROM_GLASSES_L, EventSourceType.TOUCH_EVENT_FROM_RING].includes(gesture.eventSource);
    const type = gesture.eventType ?? (touch ? Event.CLICK_EVENT : undefined);
    if (type === Event.CLICK_EVENT && (chat.phase !== 'review' || reviewedOnGlasses === chat.draft)) tap();
    if (type === Event.SCROLL_BOTTOM_EVENT && chat.phase === 'review') act('record');
  });
  paint();
}
connect().catch(e => {status=e.message;paint();});
