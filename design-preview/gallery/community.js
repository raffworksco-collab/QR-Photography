(()=>{
const host='http://127.0.0.1:18746',net=window.demoNetwork||window.fetch.bind(window);
const event=new URLSearchParams(location.search).get('event')||'UTHM Convocation';
const find=id=>document.getElementById(id),url=(path,q)=>'/local/'+path+'?'+new URLSearchParams(q);
async function api(path,q,body){const response=await net(url(path,q),body===undefined?{}:{method:'POST',body,signal:AbortSignal.timeout(45000)});const result=await response.json();if(!response.ok)throw Error(result.error);return result}
const explain=e=>e.name==='TimeoutError'?'Request timed out. Please retry.':e.message||'Connection lost. Please retry.';
function picture(id,review=false){const im=new Image();im.src=url('image',{id,review:review?'1':'0'});im.alt='Guest photo '+id;im.loading='lazy';im.style.cssText='width:100%;max-height:260px;object-fit:contain';return im}
function button(label,action){const b=document.createElement('button');b.type='button';b.className='button button-outline';b.textContent=label;b.onclick=action;return b}
if(location.origin!==host){const link=document.createElement('a');link.className='button';link.href=host+location.pathname.slice(location.pathname.lastIndexOf('/gallery/'))+location.search;link.textContent='Open interactive local demo';if(find('community'))find('community').append(link);if(find('submissions'))find('submissions').onclick=()=>location.href=link.href;return}
if(find('submissions')){
 find('submissions').onclick=async()=>{
 show('<h2>Guest submissions</h2><p role="status" id="review-note">Loading submissions…</p><div id="review-queue" class="grid"></div>');
 const note=find('review-note'),queue=find('review-queue');
 try{const rows=await api('list',{event,review:1});note.textContent=rows.length?rows.length+' awaiting review':'No submissions awaiting review.';
 for(const row of rows){const card=document.createElement('article');card.append(picture(row.id,true));for(const action of ['publish','decline'])card.append(button(action==='publish'?'Publish':'Decline',async()=>{
 const controls=[...card.querySelectorAll('button')];controls.forEach(b=>b.disabled=true);
 try{await api('review',{event,id:row.id,action},'');card.remove();note.textContent=(action==='publish'?'Published to the guest gallery.':'Submission declined.')+' '+queue.children.length+' remaining.'}catch(e){note.textContent=explain(e);controls.forEach(b=>b.disabled=false)}
 }));queue.append(card)}
 }catch(e){note.textContent=explain(e)}
 };return}
const area=find('community');if(!area)return;
area.className='film';area.innerHTML='<h2>Guest photos</h2><p>Share a moment from this event. The operator reviews each photo before it appears here.</p><label>Select photos <input id="guest-files" type="file" multiple accept="image/jpeg,image/png,image/webp"></label><button class="button button-dark" id="send-guests">Send to event</button><ul id="receipts" aria-live="polite"></ul><div id="published" class="photo-grid"></div>';
const sent=new WeakSet();find('send-guests').onclick=async e=>{
 const files=[...find('guest-files').files],b=e.currentTarget;b.disabled=true;const log=find('receipts');log.replaceChildren();
 if(!files.length)log.textContent='Choose at least one photo.';
 for(const file of files){const li=document.createElement('li');log.append(li);li.textContent=file.name+' · Sending…';try{if(!sent.has(file)){await api('upload',{event},file);sent.add(file)}li.textContent=file.name+' · Submitted for review.'}catch(err){li.textContent=file.name+' · '+explain(err)}}b.disabled=false};
let previous='';async function refresh(){try{const rows=await api('list',{event});const key=JSON.stringify(rows);if(key!==previous){find('published').replaceChildren(...rows.map(r=>picture(r.id)));previous=key}}catch{previous='';find('published').textContent='Guest photos unavailable. Reconnecting…'}}
refresh();setInterval(()=>{if(!document.hidden)refresh()},2500);window.addEventListener('focus',refresh);
const controls=document.createElement('details');controls.innerHTML='<summary>Try a demo search</summary><p>The four demo events contain the same sample portrait. You can also choose your own selfie.</p><label><input type="checkbox" id="offline-demo"> Simulate Family Reception offline</label><div id="scenarios"></div>';
const result=document.createElement('section');result.setAttribute('aria-live','polite');find('match-status').after(controls,result);
let matches=[],retryFile=null,serial=0;
async function search(file,only=''){
 const run=++serial;if(!only)matches=[];result.replaceChildren();result.textContent=only?'Retrying Family Reception…':'Checking face and searching four events…';
 try{const offline=!only&&find('offline-demo').checked?'Family Reception':'';const data=await api('search',{offline,only},file);if(run!==serial)return;
 matches.push(...data.matches);result.replaceChildren();const summary=document.createElement('p');summary.textContent=(offline?'3 of 4 events searched. Family Reception is offline.':'4 of 4 events searched.')+' '+matches.length+' possible matches.';result.append(summary);
 for(const name of ['UTHM Convocation','Faculty Portraits','Graduation Walk','Family Reception']){const rows=matches.filter(x=>x.event===name);if(rows.length){const h=document.createElement('h3');h.textContent=name;result.append(h,...rows.map(r=>picture(r.id)))}}
 if(offline){retryFile=file;result.append(button('Reconnect and retry Family Reception',()=>{find('offline-demo').checked=false;search(retryFile,'Family Reception')}))}else retryFile=null;
 }catch(err){if(run===serial){result.textContent=explain(err);if(only)result.append(button('Retry event',()=>search(file,only)))}}
}
find('match').onclick=async()=>{if(selfieBlob){const file=selfieBlob;clearSelfie();await search(file)}};
for(const [label,path] of [['One face · search four events','/local/sample'],['Two faces · validation','two-faces.jpg']])find('scenarios').append(button(label,async()=>{try{const r=await net(path);if(!r.ok)throw Error('Sample unavailable.');await search(await r.blob())}catch(e){result.textContent=explain(e)}}));
})();
