 'use strict';
const by=id=>document.getElementById(id);
const mk=(tag,text)=>{const e=document.createElement(tag);e.textContent=text;return e};
async function api(path,method='GET',data){const r=await fetch('/api/community/'+path,{method,cache:'no-store',headers:data?{'Content-Type':'application/json'}:{},body:data?JSON.stringify(data):undefined});if(!r.ok)throw Error(r.status===401?'Sign in at My account.':'Request failed ('+r.status+')');return r.json()}
function action(label,fn){const b=mk('button',label);b.type='button';b.onclick=async()=>{b.disabled=true;try{await fn();await load()}catch(e){by('status').textContent=e.message}finally{b.disabled=false}};return b}
async function load(){try{const [f,m,b]=await Promise.all([api('feed'),api('mine'),api('blocks')]);by('workspace').hidden=false;by('status').textContent='Local community';by('feed').replaceChildren();by('mine').replaceChildren();by('blocks').replaceChildren();
for(const p of f.posts){const a=mk('article','');a.append(mk('strong',p.name),mk('p',p.body),mk('small',p.created_at+' UTC'));if(p.author!==f.member_id){a.append(action(p.following?'Unfollow':'Follow',()=>api('follow','POST',{target:p.author,enabled:!p.following})),action('Block',()=>api('block','POST',{target:p.author,enabled:true})),action('Report',()=>api('posts/'+p.id+'/report','POST',{reason:'other'})))}by('feed').append(a)}
if(!f.posts.length)by('feed').append(mk('p','No approved posts yet.'));
for(const p of m.posts){const a=mk('article','');a.append(mk('strong',p.state),mk('p',p.body));if(p.state!=='withdrawn')a.append(action('Withdraw',()=>confirm('Withdraw this post?')?api('posts/'+p.id,'DELETE'):Promise.resolve()));by('mine').append(a)}
for(const id of b.targets)by('blocks').append(action('Unblock member '+id,()=>api('block','POST',{target:id,enabled:false})));
}catch(e){by('workspace').hidden=true;by('status').textContent=e.message}}
by('compose').onsubmit=async e=>{e.preventDefault();try{await api('posts','POST',{body:by('body').value});by('body').value='';await load()}catch(e){by('status').textContent=e.message}};
by('refresh').onclick=load;load();
