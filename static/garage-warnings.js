/* Meross is the authoritative door contact source; never infer open from Alexa locks. */
(()=>{
 const style=document.createElement('link');style.rel='stylesheet';style.href='/garage-warnings.css';document.head.append(style);
 const box=document.createElement('section');box.id='garage-warnings';box.setAttribute('aria-live','polite');box.setAttribute('aria-label','Garage door warnings');box.hidden=true;document.body.append(box);
 function draw(){
  const now=Date.now()/1000;
  const source=typeof state!=='undefined'?state.garage:typeof data!=='undefined'&&data.garage?.state==='live'?data.garage.data:null;
  const doors=source?.data?.items||[];
  const open=doors.filter(d=>d.source==='Meross'&&d.contact==='open'&&!d.error&&Number.isFinite(d.fetched)&&now-d.fetched>=-30&&now-d.fetched<180);
  const unknown=doors.filter(d=>d.source==='Meross'&&(d.error||!Number.isFinite(d.fetched)||now-d.fetched>=180||!['open','closed'].includes(d.contact)));
  const rows=source?.state!=='live'||doors.length<2?[{unknown:true}]:[...open,...(unknown.length?[{unknown:true}]:[])];
  box.replaceChildren(...rows.map(d=>{const tile=document.createElement('div');tile.className='garage-warning';const title=document.createElement('strong');title.textContent=d.unknown?'Garage door status unavailable':(d.garage_door_order===0?'Big / Left':'Small / Right')+' garage door OPEN';const detail=document.createElement('small');detail.textContent=d.unknown?'Check doors · reconnecting to Meross':'Meross · live door contact';tile.append(title,detail);return tile;}));box.hidden=!rows.length;
 }
 draw();setInterval(draw,1000);
})();
