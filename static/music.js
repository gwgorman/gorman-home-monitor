'use strict';
const $=id=>document.getElementById(id);
// Enumerated return targets, never an arbitrary redirect supplied in a URL.
const returnTargets={'kitchen':'http://pidakboard.local:8765/','kitchen-local':'http://127.0.0.1:8765/','kitchen-localhost':'http://localhost:8765/'};
const returnTarget=returnTargets[new URLSearchParams(location.search).get('return')];
if(returnTarget){const back=document.querySelector('header .button');back.href=returnTarget;back.textContent='← Kitchen display';document.querySelector('header .brand').href=returnTarget;}
const remembered=key=>{try{return localStorage.getItem('gorman.music.'+key)||'';}catch{return '';}};
const remember=(key,value)=>{try{localStorage.setItem('gorman.music.'+key,value);}catch{}};
let snapshot={},selected=remembered('room'),collection=remembered('collection')||'Christmas',pending=null,pendingSince=0,busy=false,lastFavorites='',lastRooms='',polling=false;
const requestedChristmas=['Holly','Holiday Traditions','Jolly Christmas',"’70s/’80s Holidays","Rockin’ Xmas",'Cool Jazz Christmas'];
const node=(tag,text,cls)=>{const e=document.createElement(tag);if(text!=null)e.textContent=text;if(cls)e.className=cls;return e;};
const norm=s=>s.toLowerCase().replace(/[^a-z0-9]/g,'');
const room=()=>snapshot.rooms?.find(r=>r.id===selected);
function message(text,error=false){$('action-status').textContent=text;$('action-status').classList.toggle('error',error);}
function controls(){$('stop-all').disabled=busy||!snapshot.enabled||!snapshot.rooms?.length;const available=room()?.state==='live'&&!busy&&snapshot.enabled;$('room').disabled=!snapshot.rooms?.length||busy;for(const id of ['play-pause','mute','volume','group','whole-house','ungroup'])$(id).disabled=!available;for(const b of document.querySelectorAll('.station-tile'))b.disabled=!available||b.dataset.playable!=='true';$('refresh').disabled=busy;}
function render(){
 const rooms=snapshot.rooms||[];
 if(!selected&&rooms.length){selected=snapshot.default_room||'';remember('room',selected);}
 const missing=selected&&!rooms.some(r=>r.id===selected);
 const sig=JSON.stringify([rooms.map(r=>[r.id,r.name]),selected]);
 if(sig!==lastRooms){$('room').replaceChildren(...rooms.map(r=>{const o=node('option',r.name);o.value=r.id;return o;}));if(missing){const o=node('option','Saved room (unavailable)');o.value=selected;o.disabled=true;$('room').append(o);}lastRooms=sig;}
 $('room').value=selected;
 $('connection').textContent=!snapshot.enabled?'Music controls disabled':snapshot.state==='live'?rooms.length+' Sonos rooms · '+(snapshot.favorites||[]).length+' saved favorites':snapshot.state==='discovering'?'Discovering Sonos…':'Sonos discovery unavailable · refresh to retry';
 const current=room(),fresh=current?.state==='live';
 $('playing-label').textContent=!fresh?'CHECKING ROOM':current.playback==='PLAYING'?'PLAYING ON':current.playback==='PAUSED_PLAYBACK'?'PAUSED ON':'SELECTED ROOM';
 $('playing-room').textContent=(fresh?(['PLAYING','PAUSED_PLAYBACK'].includes(current.playback)&&current.members?.length?current.members.join(' · '):current.name):(current?.name||'Choose a room')).toUpperCase();
 const grouped=(current?.members?.length||0)>1;
 $('group-summary').textContent=current?grouped?'Grouped: '+current.members.join(' · '):'Separate room · playback stays here':missing?'Your saved room is unavailable. Choose another room to control it.':'No rooms found yet.';
 $('ungroup').hidden=!grouped;
 $('station-name').textContent=current?.station||'SONOS';
 $('track-title').textContent=current?.track?.title||(current?.state==='unavailable'?'Room unavailable':'Choose a favorite');
 $('track-artist').textContent=[current?.track?.artist,current?.track?.album].filter(Boolean).join(' · ')||'Music continues when you return to the dashboard.';
 $('playback-state').textContent=current?.state==='unavailable'?'Room unavailable · controls paused':current?.state==='refreshing'?'Refreshing playback from Sonos…':missing?'Saved room unavailable':(current?.playback||'Checking playback').replaceAll('_',' ');
 $('play-pause').textContent=current?.playback==='PLAYING'?'Pause':'Play';$('mute').textContent=current?.muted?'Unmute':'Mute';
 if(document.activeElement!==$('volume')&&typeof current?.volume==='number'){$('volume').value=current.volume;$('volume-value').textContent=current.volume+'%';}
 const art=current?.art||'';if(art&&$('art').getAttribute('src')!==art){$('art').src=art;$('art').hidden=false;$('art-placeholder').hidden=true;}else if(!art){$('art').hidden=true;$('art-placeholder').hidden=false;}
 if(!snapshot.christmas&&collection==='Christmas')collection='’80s';
 document.body.dataset.collection=collection;
 for(const b of document.querySelectorAll('[data-collection]')){b.classList.toggle('selected',b.dataset.collection===collection);b.hidden=b.dataset.collection==='Christmas'&&!snapshot.christmas;}
 $('collection-title').textContent=collection==='Christmas'?'Christmas favorites':collection==='’80s'?'The ’80s, on repeat':'Your Sonos favorites';
 const favorites=(snapshot.favorites||[]).filter(f=>collection==='All favorites'||f.collection===collection);
 const tiles=[...favorites];
 if(collection==='Christmas')for(const title of requestedChristmas)if(!favorites.some(f=>norm(f.title).includes(norm(title))))tiles.push({title,playable:false,missing:true});
 if(collection==='’80s'&&!favorites.some(f=>norm(f.title).replace(/^ch[0-9]+/,'')==='80son8'))tiles.push({title:'’80s on 8',playable:false,missing:true});
 const signature=JSON.stringify([collection,tiles]);
 if(signature!==lastFavorites){lastFavorites=signature;$('stations').replaceChildren();for(const favorite of tiles){const b=node('button',null,'station-tile'+(!favorite.playable?' unavailable':''));b.dataset.playable=String(!!favorite.playable);b.append(node('span',collection==='Christmas'?'✦':'♫','symbol'),node('strong',favorite.title),node('small',favorite.missing?'Not saved in Sonos':favorite.playable?'Play favorite':'Favorite cannot be played'));b.onclick=()=>transport('favorite',{favorite:favorite.id});$('stations').append(b);}if(!tiles.length)$('stations').append(node('p','No favorites in this collection. Add stations in the Sonos app, then refresh.','empty'));}
 $('favorite-help').textContent=snapshot.favorites_state==='unavailable'?'Favorites could not be refreshed. Previously discovered entries may be stale. Refresh when Sonos reconnects.':collection==='Christmas'?'Missing tiles are requests, not playable stations yet. Add the matching SiriusXM stations to Sonos Favorites, then tap Refresh favorites.':collection==='’80s'?'Save ’80s on 8 and your favorite ’80s party / dance channels in Sonos, then refresh. Tiles use the actual saved station names.':'These are the favorites saved in Sonos—not a separate SiriusXM favorites list.';
 controls();
}
async function refresh(){if(polling)return;polling=true;try{const r=await fetch('/api/music'+(selected?'?room='+encodeURIComponent(selected):''),{cache:'no-store'});if(!r.ok)throw Error('Music service unavailable');snapshot=await r.json();if(pending){const result=snapshot.commands?.find(x=>x.id===pending);if(result&&result.state!=='pending'){pending=null;busy=false;message(result.message,result.state==='error');}else if(!result&&Date.now()-pendingSince>20000){pending=null;busy=false;message('Command status was lost after reconnecting. Check playback before trying again.',true);}}render();}catch{snapshot={...snapshot,state:'unavailable',rooms:(snapshot.rooms||[]).map(r=>({...r,state:'unavailable'}))};$('connection').textContent='Music connection lost · retrying';controls();}finally{polling=false;}}
async function command(action,extra={}){if(busy)return;busy=true;controls();message('Sending to Sonos…');try{const r=await fetch('/api/music',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({action,room:selected,...extra})});const d=await r.json();if(!r.ok)throw Error(d.error||'Command rejected');pending=d.id;pendingSince=Date.now();await refresh();}catch(e){busy=false;message(e.message,true);controls();}}
function choose(dialog){return new Promise(resolve=>{dialog.addEventListener('close',()=>resolve(dialog.returnValue),{once:true});dialog.returnValue='cancel';dialog.showModal();});}
async function transport(action,extra={}){if(busy||!room())return;let scope='room';if(room().members?.length>1){$('scope-title').textContent=action==='pause'?'Pause which rooms?':'Where should this play?';$('scope-members').textContent=room().members.join(' · ');scope=await choose($('scope-dialog'));if(!['room','group'].includes(scope))return;}await command(action,{...extra,scope});}
async function grouping(whole=false){if(busy||!room())return;const target=room();$('group-title').textContent=whole?'Play throughout the house?':'Add rooms to this group';$('group-choices').replaceChildren();for(const r of snapshot.rooms||[]){const label=node('label'),input=node('input');input.type='checkbox';input.value=r.id;const existing=r.coordinator===target.coordinator;input.checked=whole||existing;input.disabled=whole||existing;label.append(input,node('span',r.name+(existing?' · already grouped':'')));$('group-choices').append(label);}const answer=await choose($('group-dialog'));if(answer!=='apply')return;const rooms=[...$('group-choices').querySelectorAll('input:checked')].map(i=>i.value);await command(whole?'whole_house':'join',{rooms,confirm:true});}
$('room').onchange=()=>{selected=$('room').value;remember('room',selected);render();message('Room selected. Playback unchanged.');refresh();};
for(const b of document.querySelectorAll('[data-collection]'))b.onclick=()=>{collection=b.dataset.collection;remember('collection',collection);render();};
$('stop-all').onclick=()=>command('stop_all');
$('play-pause').onclick=()=>transport(room()?.playback==='PLAYING'?'pause':'play');$('mute').onclick=()=>command('mute',{value:!room()?.muted});
$('volume').oninput=()=>{$('volume-value').textContent=$('volume').value+'%';};$('volume').onchange=()=>command('volume',{value:Number($('volume').value)});
$('refresh').onclick=()=>command('refresh');$('group').onclick=()=>grouping();$('whole-house').onclick=()=>grouping(true);
$('ungroup').onclick=async()=>{if(confirm('Separate '+room().name+' from its current Sonos group?'))await command('ungroup',{confirm:true});};
$('art').onerror=()=>{$('art').hidden=true;$('art-placeholder').hidden=false;};
async function weather(){try{const r=await fetch('/api/status');if(!r.ok)throw Error();const d=await r.json();const active=(d.alerts?.data||[]).filter(a=>a.expires>Date.now()/1000);const stale=d.alerts?.state!=='live'||!d.alerts?.updated||Date.now()/1000-d.alerts.updated>180;$('weather-alert').hidden=!active.length&&!stale;if(active.length)$('weather-alert').textContent=active.map(a=>a.headline||a.event).join(' · ');else if(stale)$('weather-alert').textContent='Weather alert updates unavailable. Check another weather source.';}catch{$('weather-alert').hidden=false;$('weather-alert').textContent='Weather alerts unavailable. Check another weather source.';}}
refresh();weather();setInterval(refresh,2000);setInterval(weather,30000);
