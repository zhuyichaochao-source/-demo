// Only the user's override is editable. The bundled workflow stays on the server.
const MAX_TEXT=64000
export function mountSkillProfiles(settings){
  const field=document.createElement('div')
  field.id='pv-skill-settings'
  field.innerHTML=`
    <div class="bd-skill-row">
      <span id="bd-skill-current" translate="no" dir="auto" hidden></span>
      <button type="button" id="bd-skill-edit" hidden>编辑</button>
      <button type="button" id="bd-skill-upload">上传 Skill</button>
      <input type="file" id="bd-skill-file" accept=".md,.txt,text/plain,text/markdown" hidden>
    </div>
    <div class="bd-skill-row bd-skill-feedback" hidden>
      <span id="bd-skill-status" role="status"></span>
      <button type="button" id="bd-skill-refresh" hidden>重新加载</button>
    </div>`
  settings.append(field)
  const editor=document.createElement('dialog')
  editor.id='bd-skill-editor'
  editor.setAttribute('aria-labelledby','bd-skill-heading')
  editor.innerHTML=`
    <form>
      <h3 id="bd-skill-heading"></h3>
      <label for="bd-skill-name">名称</label>
      <input id="bd-skill-name" type="text" autocomplete="off" required>
      <div class="bd-skill-row"><label for="bd-skill-text">指令</label>
        <output id="bd-skill-count" for="bd-skill-text" translate="no"></output></div>
      <textarea id="bd-skill-text" required spellcheck="false"></textarea>
      <p>保存后将替代当前指令。文件保存在本机，名称和内容会随科研工作流请求发给所选模型。请勿填写密钥。</p>
      <div role="alert" id="bd-skill-error" hidden></div>
      <div class="bd-skill-actions">
        <button type="button" id="bd-skill-delete">移除</button>
        <button type="button" id="bd-skill-cancel">取消</button>
        <button type="submit" id="bd-skill-save">保存并使用</button>
      </div>
    </form>`
  document.body.append(editor)
  const get=id=>document.getElementById('bd-skill-'+id)
  const current=get('current'),upload=get('upload'),edit=get('edit'),feedback=get('status'),retry=get('refresh')
  const name=get('name'),text=get('text'),file=get('file'),remove=get('delete'),cancel=get('cancel'),save=get('save')
  const form=editor.querySelector('form'),error=get('error'),mode=document.getElementById('flowMode')
  const offline=location.protocol==='file:'
  let revision,active,pending,confirmDelete=false,importing=false
  const locked=()=>!!pending||!!window.bioFlow?.busy||importing
  function controls(){
    field.hidden=offline||mode.getAttribute('aria-pressed')!=='true'
    upload.disabled=edit.disabled=locked()||revision===undefined
    retry.disabled=locked()
    remove.disabled=cancel.disabled=save.disabled=locked()
    name.readOnly=text.readOnly=locked()
  }
  function status(message='',reload=false){
    feedback.textContent=message
    feedback.parentElement.hidden=!message
    retry.hidden=!reload
  }
  function problem(message=''){
    error.textContent=message
    error.hidden=!message
  }
  function commit(data){
    const next=data.profiles[0]
    if(revision!==undefined&&revision!==data.revision)
      window.dispatchEvent(new Event('biodesk-skill-change'))
    revision=data.revision
    active=next
    current.textContent=current.title=active?.name||''
    current.hidden=edit.hidden=!active
    upload.textContent=active?'替换文件':'上传 Skill'
    status()
  }
  async function request(payload){
    const response=await (window.deskLink?.skills?.(payload)??fetch('/skills',{
      method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(payload)
    }))
    if(!response.ok)throw Error()
    const data=await response.json()
    if(data.error)return data
    if(!Array.isArray(data.profiles)||data.profiles.length>1||typeof data.revision!=='string'||
      (data.profiles[0]?.id??'default')!==data.active)throw Error()
    return data
  }
  function change(body){
    if(pending||offline)return pending
    pending=(async()=>{
      try{
        const data=await request(body.op==='list'?body:{...body,revision})
        if(data.conflict){
          // Preserve this draft, but require explicit consent to replace a newer edit.
          const fresh=await request({op:'list'})
          if(fresh.error)throw Error()
          commit(fresh)
          remove.hidden=true
          save.textContent='确认替换'
          problem('其他窗口已修改设置。确认替换将使用当前草稿，取消可保留另一窗口的修改。')
        }else if(data.error){
          if(editor.open)problem(data.error)
          else status(data.error,true)
        }else{
          commit(data)
          if(editor.open)editor.close()
          return true
        }
      }catch{
        if(editor.open)problem('未能保存，请检查本机服务后重试。')
        else status('未能读取设置，请检查本机服务后重试。',true)
      }finally{
        pending=undefined
        controls()
      }
      return false
    })()
    controls()
    return pending
  }
  function resetConfirm(){
    confirmDelete=false
    remove.textContent='移除'
    problem()
  }
  function count(){
    const n=Array.from(text.value).length
    get('count').textContent=n+' / '+MAX_TEXT
    get('count').classList.toggle('over',n>MAX_TEXT)
  }
  function open(item,editing){
    name.value=item.name
    text.value=item.text
    get('heading').textContent=editing?'编辑 Skill':active?'替换 Skill':'上传 Skill'
    save.textContent='保存并使用'
    remove.hidden=!editing
    resetConfirm()
    count()
    editor.showModal()
    name.focus()
    name.select()
  }
  edit.onclick=()=>{if(active&&!locked())open(active,true)}
  retry.onclick=()=>change({op:'list'})
  form.oninput=()=>{resetConfirm();count()}
  form.onsubmit=e=>{
    e.preventDefault()
    if(locked())return
    resetConfirm()
    if(!name.value.trim()||Array.from(name.value.trim()).length>48)return problem('名称应为 1 至 48 个字符。')
    if(!text.value.trim()||text.value.includes('\0')||Array.from(text.value).length>MAX_TEXT)
      return problem('请输入 1 至 64000 个字符的纯文本指令。')
    change({op:'save',id:active?.id||'',name:name.value.trim(),text:text.value})
  }
  remove.onclick=()=>{
    if(!active||locked()||remove.hidden)return
    if(confirmDelete)return change({op:'delete',id:active.id})
    confirmDelete=true
    remove.textContent='确认移除'
    problem('移除后将恢复默认设置。再次点击确认移除。')
  }
  cancel.onclick=()=>editor.close()
  editor.oncancel=e=>{if(locked())e.preventDefault()}
  editor.onclose=()=>{form.reset();problem()}
  upload.onclick=()=>file.click()
  file.onchange=async()=>{
    const source=file.files?.[0]
    file.value=''
    if(!source||locked())return
    importing=true
    controls()
    try{
      if(!/\.(md|txt)$/i.test(source.name)||source.size>4*MAX_TEXT+3)throw Error()
      const value=new TextDecoder('utf-8',{fatal:true}).decode(await source.arrayBuffer())
      if(!value.trim()||value.includes('\0')||Array.from(value).length>MAX_TEXT)throw Error()
      status()
      open({name:Array.from(source.name.replace(/\.[^.]+$/,'')).slice(0,48).join(''),text:value},false)
    }catch{status('请选择 UTF-8 编码的 .md 或 .txt 文件，最多 64000 个字符。')}
    finally{importing=false;controls()}
  }
  new MutationObserver(controls).observe(mode,{attributes:true,attributeFilter:['aria-pressed','disabled']})
  new MutationObserver(()=>{
    if(!settings.hidden&&!locked()&&!editor.open)change({op:'list'})
  }).observe(settings,{attributes:true,attributeFilter:['hidden']})
  controls()
  change({op:'list'})
  return {async forTurn(){
    // A different workbench window may have replaced or removed the override.
    if(!offline&&!await (pending||change({op:'list'}))&&(revision!==undefined||window.deskLink?.skills))
      throw Error('未能读取设置，请检查本机服务后重试。')
    return active?{name:active.name,text:active.text}:undefined
  }}
}
