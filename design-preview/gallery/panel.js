const el=id=>document.getElementById(id),eventName=new URLSearchParams(location.search).get('event')||'UTHM Convocation';el('name').textContent=eventName;
const views=['Overview','Import photos','Review & publish','Connection'],assets=['assets/convocation.webp','assets/as-film-studio.jpg','media/3/preview.jpg'];let photos=assets.map((src,i)=>({src,code:'UTHM-0000'+(i+1),live:i===0})),current=0,files=[],paused=false,done=0,auto=false,online=true,timer,mode='all';
const btn=(text,act,klass='')=>'<button class="'+klass+'" data-act="'+act+'">'+text+'</button>';
function show(html){el('contents').innerHTML=html;if(!el('sheet').open)el('sheet').showModal();brandPaint()}
function pass(crew){show('<div class="qrpass '+(crew?'crew':'guest')+'"><small><i data-mark></i> &nbsp; '+(crew?'CREW / PAIRING':'GUEST / GALLERY')+'</small><h2>'+(crew?'Connect photographer':'Guest gallery pass')+'</h2><strong id="pass-event"></strong><img class="code" src="'+(crew?'crew-qr.svg':'event-qr.svg')+'" alt="Demo QR code"><p>'+(crew?'In QR Photographer, select Connect to event and scan the operator’s code.':'Scan the event code to find and download your photos.')+'</p><footer>'+(crew?'<label for="crew-url">Demo pairing link</label><input id="crew-url" readonly><div class="crew-actions"><button id="crew-copy">Copy link</button><button id="crew-share" class="cta">Share link ↗</button></div><p role="status" id="share-note">Open this link on a crew phone connected to the event Wi-Fi.</p>':'<a class="btn" href="operator-qr.png" download="QR-contoh.png">Save QR as PNG ↓</a>')+'</footer></div>');el('pass-event').textContent=eventName;if(crew)setupCrewLink()}
function list(){return photos.slice(-3).reverse().map(p=>'<article><img class="thumb" src="'+p.src+'"><b>'+p.code+'</b><span>'+ (p.live?'● Published':'○ In review')+'</span></article>').join('')}
function render(){el('tabs').innerHTML=views.map((v,i)=>'<button data-act="v'+i+'" aria-current="'+(i===current)+'">'+['◫','↑','▦','◎'][i]+' &nbsp; '+v+'</button>').join('');const launch='<div class="box stack"><h2>Event access</h2><button class="launch" data-act="guest"><b>Guest pass ↗</b><span>QR code for viewing photos</span></button><button class="launch" data-act="crew"><b>Connect photographer ↗</b><span>QR code for sending photos</span></button></div>';
el('view').innerHTML=current===0?'<div class="board"><div class="covercard"><small>EVENT COLLECTION</small><h2>'+photos.length+' studio photos</h2>'+btn('Import photos ＋','v1')+'</div>'+launch+'</div><section class="film"><div class="spread"><h2>Recent photos</h2>'+btn('Open review →','v2')+'</div>'+list()+'</section>':
current===1?'<section class="box"><h2>Import to collection</h2><div class="drop"><h2>Choose event photos</h2>'+btn('Select JPGs','pick','cta')+' '+btn('Select folder','folder')+'<input hidden id="pick" type="file" multiple accept="image/jpeg"><input hidden id="folder" type="file" webkitdirectory></div><div class="toolbar"><label>Photo code <input id="prefix" value="UTHM" maxlength="10"></label><label>Session <select><option>Morning</option><option>Afternoon</option></select></label><label>Zone <select><option>Stage</option><option>Lobby</option></select></label></div>'+btn('Import batch','start','cta')+'</section><section class="film"><h2>Batch status</h2><progress id="progress"></progress><p id="count"></p>'+btn('Pause / resume','pause')+'</section>':
current===2?'<section class="box"><div class="spread"><h2>Photo review</h2>'+btn('Auto-publish '+(auto?'● Active':'○ Off'),'auto')+'</div><div class="toolbar">'+['all','held','live'].map(m=>btn(m,'filter'+m,m===mode?'cta':'')).join('')+'</div><p></p><div class="grid">'+photos.map((p,i)=>mode==='held'&&p.live||mode==='live'&&!p.live?'':'<article class="shot"><img src="'+p.src+'"><h3>'+p.code+'</h3><p>'+(p.live?'Published':'Awaiting review')+'</p>'+btn('Review photo →','edit'+i)+'</article>').join('')+'</div></section>':
'<div class="board"><div class="box"><h2>Event connection</h2><p class="signal">'+(online?'● Gateway connected':'○ Gateway disconnected')+'</p><p>'+(online?'The gallery is available online and on event Wi-Fi.':'Use the Wi-Fi gallery while the gateway reconnects.')+'</p>'+btn(online?'Simulate disconnect':'Reconnect','network')+'<details><summary>Quick start</summary><p>Connect a photographer, import JPGs, publish your selection and scan the guest pass.</p></details></div>'+launch+'</div>';if(current===1){for(const id of ['pick','folder'])el(id).onchange=e=>{clearInterval(timer);timer=null;files=[...e.target.files].filter(f=>/\.jpe?g$/i.test(f.name));done=0;paused=false;stats()};stats()}}
function stats(){if(!el('count'))return;el('count').textContent=files.length?done+' / '+files.length+' processed'+(paused?' · Paused':''):'No files selected';el('progress').max=files.length||1;el('progress').value=done}
document.onclick=e=>{if(e.target.closest('.close'))return el('sheet').close();const a=e.target.closest('[data-act]')?.dataset.act;if(!a)return;if(/^v\d$/.test(a)){current=+a[1];render()}else if(a==='guest'||a==='crew')pass(a==='crew');else if(a==='pick'||a==='folder')el(a).click();else if(a==='pause'){paused=!paused;stats()}else if(a==='start'&&files.length&&!timer){const prefix=(el('prefix').value||'UTHM').replace(/[^a-z0-9]/ig,'');timer=setInterval(()=>{if(paused)return;if(done>=files.length){clearInterval(timer);timer=null;return}photos.push({src:URL.createObjectURL(files[done++]),code:prefix+'-'+String(photos.length+1).padStart(5,'0'),live:auto});stats()},400)}else if(a.startsWith('filter')){mode=a.slice(6);render()}else if(a==='auto'||a==='network'){if(a==='auto')auto=!auto;else online=!online;render()}else if(a.startsWith('edit')){const i=+a.slice(4),p=photos[i];show('<h2>'+p.code+'</h2><div class="grid"><figure><img width="100%" src="'+p.src+'"><figcaption>Original</figcaption></figure><figure><img width="100%" style="filter:brightness(1.12) saturate(1.08)" src="'+p.src+'"><figcaption>Retouch preview</figcaption></figure></div>'+btn(p.live?'Hold photo':'Publish photo','publish'+i,'cta'))}else if(a.startsWith('publish')){const p=photos[+a.slice(7)];p.live=!p.live;el('sheet').close();render()}};render();

function setupCrewLink(){
 const input=el('crew-url'),note=el('share-note');
 input.value='https://qrphotography.example/pair?event='+encodeURIComponent(eventName);
 const payload={title:'QR Photographer · '+eventName,text:'Photographer pairing (demo)',url:input.value};
 async function copy(){try{await navigator.clipboard.writeText(input.value);note.textContent='Demo link copied.'}catch{input.focus();input.select();note.textContent='Press Ctrl+C to copy the link.'}}
 el('crew-copy').onclick=copy;
 el('crew-share').onclick=async()=>{try{if(!navigator.share){await copy();note.textContent+=' Paste it into a message to the crew.';return}await navigator.share(payload)}catch(e){if(e.name!=='AbortError')await copy()}};
}
const bannerKey = 'guest-banner:' + eventName;
const defaults = {heading:eventName, eyebrow:'Convocation collection', caption:'Official photos'};
let banner = JSON.parse(localStorage.getItem(bannerKey) || 'null') || defaults;
function updateGuestLink(){
 const link=document.querySelector('.mast a');
 link.href='index.html?'+new URLSearchParams({event:eventName,...banner});
}
updateGuestLink();
el('banner-settings').onclick=()=>{
 show('<h2>Guest banner settings</h2><form id="banner-form"><label>Collection label<input name="eyebrow" maxlength="64" required></label><label>Headline<input name="heading" maxlength="80" required></label><label>Caption<input name="caption" maxlength="100" required></label><button class="cta">Save banner</button></form>');
 const form=el('banner-form');
 for(const key of Object.keys(defaults))form.elements[key].value=banner[key];
 form.onsubmit=e=>{
   e.preventDefault();
   const next=Object.fromEntries(new FormData(form));
   for(const key of Object.keys(defaults)){next[key]=next[key].trim();if(!next[key]){form.elements[key].focus();return}}
   localStorage.setItem(bannerKey,JSON.stringify(next));banner=next;updateGuestLink();el('sheet').close();
 };
};
