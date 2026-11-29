// Regression check: room/collection persistence and live labels; no audio commands.
import fs from 'node:fs';
const tabs=await(await fetch('http://127.0.0.1:19227/json/list')).json();const p=tabs.find(p=>p.type==='page');const ws=new WebSocket(p.webSocketDebuggerUrl);await new Promise(r=>ws.onopen=r);let seq=0;const pending=new Map();let writes=0;
ws.onmessage=e=>{const d=JSON.parse(e.data);if(d.method==='Network.requestWillBeSent'&&d.params.request.method==='POST')writes++;if(pending.has(d.id)){const [r,j]=pending.get(d.id);pending.delete(d.id);d.error?j(Error(JSON.stringify(d.error))):r(d.result);}};
const call=(method,params={})=>new Promise((r,j)=>{const id=++seq;pending.set(id,[r,j]);ws.send(JSON.stringify({id,method,params}));});
async function evaluate(expression){const r=await call('Runtime.evaluate',{expression,awaitPromise:true,returnByValue:true});if(r.exceptionDetails)throw Error(JSON.stringify(r.exceptionDetails));return r.result.value;}
async function wait(expression){return evaluate(`(async()=>{const end=Date.now()+30000;while(Date.now()<end){if(${expression})return true;await new Promise(r=>setTimeout(r,150));}throw Error('Wait failed');})()`);}
try{
 await call('Network.enable');await call('Emulation.setDeviceMetricsOverride',{width:1920,height:1080,deviceScaleFactor:1,mobile:false});
 await wait("(snapshot.rooms||[]).some(r=>r.name==='Family Room')");
 await evaluate("document.getElementById('room').value=snapshot.rooms.find(r=>r.name==='Family Room').id;document.getElementById('room').dispatchEvent(new Event('change'));document.querySelector('[data-collection=\"’80s\"]').click();");
 await wait("room()?.name==='Family Room'&&room()?.state==='live'&&!document.getElementById('play-pause').disabled");
 await call('Page.navigate',{url:'http://pidisplay1.local:8780/'});await wait("document.getElementById('nav')?.children.length>0");await call('Page.navigate',{url:'http://pidisplay1.local:8780/music.html'});
 await wait("typeof room==='function'&&room()?.name==='Family Room'&&room()?.state==='live'&&!document.getElementById('play-pause').disabled");
 const resumed=await evaluate("({room:room().name,collection,playback:room().playback,heading:document.getElementById('playing-label').textContent,outputs:document.getElementById('playing-room').textContent,volume:document.getElementById('volume').value})");if(resumed.collection!=='’80s')throw Error('Collection lost');console.log(JSON.stringify({resumed}));
 const assertions=await evaluate(`(()=>{const before=structuredClone(snapshot),saved=selected;const r=room();r.playback='PLAYING';r.members=['Family Room','Dining Room'];render();const group=document.getElementById('playing-room').textContent==='FAMILY ROOM · DINING ROOM';snapshot.rooms=snapshot.rooms.filter(r=>r.id!==saved);render();const missing=selected===saved&&document.getElementById('play-pause').disabled&&document.getElementById('room').selectedOptions[0].textContent.includes('unavailable');snapshot=before;render();return {groupLabel:group,missingRoomDoesNotControlOffice:missing};})()`);if(!assertions.groupLabel||!assertions.missingRoomDoesNotControlOffice)throw Error('State regression');console.log(JSON.stringify(assertions));
 await call('Page.reload');await wait("typeof room==='function'&&room()?.name==='Family Room'&&room()?.state==='live'&&!document.getElementById('play-pause').disabled");console.log(JSON.stringify({reloadRetainedRoom:true,audioCommands:writes}));if(writes)throw Error('Unexpected audio command');
 const shot=await call('Page.captureScreenshot',{format:'png'});fs.mkdirSync('verification',{recursive:true});fs.writeFileSync('verification/music-return-fixed.png',Buffer.from(shot.data,'base64'));
}finally{ws.send(JSON.stringify({id:++seq,method:'Browser.close'}));ws.close();}
