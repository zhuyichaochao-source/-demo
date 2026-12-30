import {createElement as h,Fragment,useSyncExternalStore,useState as useLocalState} from 'react'
import {StructureQuickStylesControls} from 'molstar/lib/mol-plugin-ui/structure/quick-styles'
import {StructureProceduralAnimationControls} from 'molstar/lib/mol-plugin-ui/structure/procedural-animation'
import {translateLabel as t} from './i18n'

const panel=()=>window.viewerLayout.comparison
const useState=()=>useSyncExternalStore(panel().subscribe,panel().snapshot)
const palettes={'structure-index':'按结构','chain-id':'按链','sequence-id':'彩虹色','secondary-structure':'二级结构',
  green:'翡翠绿',blue:'蓝色',orange:'橙色',red:'红色',purple:'紫色'}
const ribbons=[['cartoon','丝带'],['ribbon','扁平'],['tube','管状'],['backbone','骨架'],['putty','变径管']]
const shapes=[['default','默认'],['ball-and-stick','球棍'],['spacefill','空间填充'],['line','线框'],['surface','表面']]

function Rename({row,busy}){
  const [edit,setEdit]=useLocalState(null)
  if(!edit)return h('button',{type:'button',className:'bd-name-action',id:'bd-rename',disabled:busy,
    title:t('重命名结构'),onClick:()=>setEdit({ref:window.bioRenderer.structureRef(row.id),name:row.name})},'改名')
  function save(name){
    try{
      panel().rename(row.id,name,edit.ref)
      setEdit(null)
    }catch(e){setEdit({...edit,error:e.message})}
  }
  return h('form',{className:'bd-edit-name',onSubmit:e=>{e.preventDefault();save(edit.name)},
    onKeyDown:e=>{e.stopPropagation();if(e.key==='Escape'&&!e.nativeEvent.isComposing)setEdit(null)}},
    h('div',{className:'bd-row'},
      h('input',{id:'bd-structure-name',type:'text',value:edit.name,autoFocus:true,autoComplete:'off',
        'aria-label':t('结构名称'),spellCheck:false,onFocus:e=>e.target.select(),
        onChange:e=>setEdit({...edit,name:e.target.value,error:''})}),
      h('button',{className:'bd-name-action bd-name-save',type:'submit',disabled:busy},'保存'),
      h('button',{className:'bd-name-action',type:'button',onClick:()=>setEdit(null)},'取消')),
    h('div',{className:'bd-name-origin'},
      h('span',{translate:'no',title:row.label},row.label),
      row.custom&&h('button',{type:'button',disabled:busy,onClick:()=>save(null)},'恢复默认名称')),
    edit.error&&h('div',{role:'alert',className:'bd-target-error'},edit.error))
}

function ScopeGroup({rows,options,selected,busy}){
  const en=document.documentElement.lang==='en'
  const ids=new Set(selected.map(r=>r.id))
  function toggle(id,checked){
    const next=new Set(ids)
    if(checked)next.add(id)
    else next.delete(id)
    if(next.size)panel().choose([...next].join(','))
  }
  return h('details',{id:'bd-scope-group',translate:'no'},
    h('summary',null,(en?'Select multiple':'多选结构')+' · '+selected.length+'/'+rows.length),
    h('div',{className:'bd-scope-list'},rows.map(({id},i)=>{
      const checked=ids.has(id)
      const text=options[i].text
      return h('label',{key:id,title:text},
        h('input',{type:'checkbox',value:id,checked,disabled:busy||checked&&ids.size===1,
          onChange:e=>toggle(id,e.target.checked)}),
        h('span',null,text))
    })))
}

export function TargetHeader(){
  const {rows,options,busy,target,error,selected}=useState()
  const single=selected.length===1?selected[0]:undefined
  const en=document.documentElement.lang==='en'
  return h('div',{className:'bd-target-header',lang:document.documentElement.lang},
    rows.length>0&&h('div',{className:'bd-row bd-scope'},
      h('label',{htmlFor:'bd-display-target'},'作用范围'),
      h('select',{id:'bd-display-target',translate:'no',value:target,disabled:busy||rows.length===1,
        'aria-label':t('作用范围'),title:single?.label||selected.map(r=>r.name).join(en?', ':'、'),
        onChange:e=>panel().choose(e.target.value)},
      options.map(o=>h('option',{key:o.value,value:o.value},o.text))),
      single&&h(Rename,{row:single,busy,key:single.id})),
    rows.length>2&&h(ScopeGroup,{rows,options,selected,busy}),
    rows.length>1&&h('div',{id:'bd-rotation-hint',translate:'no'},single
      ?(en?'Left-drag to rotate around its center.':'左键拖动，绕所选结构的中心旋转。')
      :(en?'Left-drag to rotate around the shared center.':'左键拖动，绕所选结构的共同中心旋转。')),
    error&&h('div',{role:'alert',className:'bd-target-error'},error))
}

function group(items,action,active,disabled){
  return h('div',{className:'bd-target-group'},items.map(([value,label,title])=>h('button',{
    key:value,type:'button',className:'msp-btn','data-bd-action':action,'data-bd-value':value,
    title:title||label,disabled,'aria-pressed':active(value),
    onClick:()=>action==='style'?window.viewerLayout.changeStyle(value):panel().manual(action,[value])
  },label)))
}

export function StructureShortcuts(){
  const {rows,target,busy}=useState()
  const available=rows.length&&target==='main'
  const pending=window.viewerLayout.surfaceBusy()
  const shortcut=(detail,key)=>h('button',{type:'button',className:'msp-btn bd-native-'+key,
    disabled:!available||busy||pending===key,'aria-pressed':window.bioRenderer.appearance.cxSurface===key,
    title:available?detail:'请先选择顶部打开的文件对应的结构。',
    onClick:()=>window.dispatchEvent(new CustomEvent('biodesk-native-style',{detail}))
  },detail)
  return h('div',{className:'bd-target-group bd-native-shortcuts'},
    shortcut('ChimeraX 表面','plain'),shortcut('静电势着色','esp'))
}

function Display({light}){
  const {selected,busy}=useState()
  const disabled=busy||!selected.length
  const matches=k=>selected.length>0&&selected.every(row=>row.type===k)
  const color=selected[0]?.color
  const common=selected.every(row=>row.color===color)
  const current=common&&Object.hasOwn(palettes,color)?color:''
  const outline=window.bioRenderer.treeStatus().outline
  const width=window.bioRenderer.appearance.outlineWidth
  return h(Fragment,null,
    group(ribbons,'style',matches,disabled||selected.some(r=>!r.polymer||r.id==='main'&&!window.viewerLayout.canRibbon())),
    group(shapes,'style',matches,disabled),
    selected.some(r=>r.isolated)&&h('div',{className:'bd-atom-hint'},'无化学键的结构在球棍模式下只显示原子。'),
    h('label',{className:'bd-row bd-color'},h('span',null,'配色'),
      h('select',{value:current,id:'bd-display-color',disabled:disabled||selected.some(r=>r.type==='chimerax-surface'),
          onChange:e=>panel().manual('color',[e.target.value]),'aria-label':'结构配色'},
        !current&&h('option',{value:'',disabled:true},common?'当前配色':'多种配色'),
        Object.entries(palettes).map(([id,label])=>h('option',{value:id,key:id},t(label))))),
    h('div',{className:'bd-light'},h('span',null,'全局光照'),
      h('div',{className:'bd-target-group'},[false,true].map(on=>h('button',{
        key:String(on),className:'msp-btn',type:'button',disabled:busy,'aria-pressed':on===outline,
        id:on?'pv-outline':'pv-normal',onClick:()=>light(on,width)
      },on?'插画':'标准')))),
    outline&&h('label',{className:'bd-row bd-line-width'},
      h('span',null,'描边粗细'),
      h('input',{type:'range',id:'pv-outline-width',min:1,max:4,step:1,value:width,
        onInput:e=>{window.bioRenderer.setOutlineWidth(e.target.valueAsNumber);panel().refresh()}}),
      h('output',{htmlFor:'pv-outline-width'},width)))
}

function Motion(){
  const {selected,busy}=useState()
  const disabled=busy||!selected.length
  const spinning=selected.length>0&&selected.every(r=>r.spinning)
  return group([['dynamics','动态效果'],['uncertainty','不确定性','根据 B 因子或 RMSF 设置振幅。'],
    spinning?['stop-spin','停转']:['spin','自转'],['clear','清除','停止目标的振动和自转。']],
    'animation',value=>value==='stop-spin'||value!=='clear'&&selected.length>0&&selected.every(row=>row.animation===value),disabled)
}

export function createTargetPanels(light){
  class StylePanel extends StructureQuickStylesControls{
    renderControls(){return h(Display,{light:(on,width)=>light(this.plugin,on,width)})}
  }
  class MotionPanel extends StructureProceduralAnimationControls{
    renderControls(){return h(Motion)}
  }
  return items=>{
    // Keep the display controls and their selector together even with the
    // detailed assembly controls expanded for a single reference.
    const rest=items.filter(item=>item.type!==StructureQuickStylesControls&&item.type!==StructureProceduralAnimationControls)
    return [rest[0],h(StylePanel,{key:'styles'}),h(MotionPanel,{key:'motion'}),...rest.slice(1)]
  }
}

export const targetSkin=`
  .msp-plugin .bd-target-header{position:sticky;top:0;z-index:4;background:#f0eee8;color:#124f42}
  .msp-plugin .bd-target-error{padding:6px 9px;font-size:12px;color:#93351a;white-space:normal;line-height:1.4}
  .msp-plugin .bd-row,.msp-plugin .bd-light{display:flex;align-items:center;gap:8px;padding:4px 7px;font-size:12px}
  .msp-plugin .bd-target-header .bd-row{background:#dceee7;border-bottom:1px solid #b0cdc2}
  .msp-plugin .bd-scope{flex-wrap:wrap;gap:5px;font-weight:600}
  .msp-plugin .bd-scope select:disabled{opacity:1;color:#322c25}
  .msp-plugin #bd-scope-group{padding:0 8px;font-size:12px;background:#e9f4ef}
  .msp-plugin #bd-scope-group summary{display:list-item;cursor:pointer;font-weight:600;line-height:24px}
  .msp-plugin .bd-scope-list{max-height:min(144px,25vh);overflow-y:auto;padding-bottom:4px}
  .msp-plugin .bd-scope-list label{display:flex;align-items:center;gap:6px;cursor:pointer;line-height:23px}
  .msp-plugin .bd-scope-list input{flex:none;margin:0;accent-color:#127960}
  .msp-plugin .bd-scope-list span{white-space:nowrap;overflow:hidden;text-overflow:ellipsis}
  .msp-plugin #bd-rotation-hint{padding:4px 8px;font-size:11px;line-height:1.4;white-space:normal;color:#466359}
  .msp-plugin .bd-name-action{font-size:12px;font-weight:600;height:27px;background:transparent;border:1px solid #8cbcab;color:#105948;border-radius:4px;padding:0 6px;cursor:pointer}
  .msp-plugin .bd-name-action:hover,.msp-plugin .bd-name-save{background:#10644f;color:white}
  .msp-plugin .bd-edit-name{flex:0 0 100%;min-width:0}
  .msp-plugin .bd-edit-name .bd-row{padding:2px 0 5px;border:0;gap:4px}
  .msp-plugin .bd-edit-name input{width:1px;flex:1;min-width:0;font-size:13px;font-weight:400;line-height:25px;padding:0 6px;background:white;border:1px solid #147a61;border-radius:4px;color:#242b27}
  .msp-plugin .bd-name-origin{display:flex;align-items:center;gap:4px;font-size:11px;font-weight:400;color:#3a5e54;line-height:19px}
  .msp-plugin .bd-name-origin span{flex:1;overflow:hidden;white-space:nowrap;text-overflow:ellipsis}
  .msp-plugin .bd-name-origin button{background:transparent;color:#105948;font-size:11px;border:0;text-decoration:underline;cursor:pointer}
  .msp-plugin .bd-row select{font-size:12px;border:1px solid #c9c5b8;border-radius:4px;color:#322c25;background:#fffefa;min-width:0;flex:1;width:1px;height:27px;padding-left:5px}
  .msp-plugin .bd-target-group{display:flex;gap:2px;margin-bottom:2px;flex:1}
  .msp-plugin .bd-target-group .msp-btn{width:auto;min-width:0;flex:1 1 auto;padding:0 3px;text-align:center;font-size:12px;white-space:nowrap;line-height:29px;height:29px}
  .msp-plugin .bd-target-header[lang=en] ~ * .bd-target-group .msp-btn{font-size:11px;padding:0 2px}
  .msp-plugin .bd-target-group button[aria-pressed=true]{background:#d8ede5;color:#125949;font-weight:600;box-shadow:inset 0 -2px #147a61}
  .msp-plugin .bd-target-group button:disabled{opacity:.5}
  .msp-plugin .bd-atom-hint{font-size:12px;line-height:1.4;padding:4px 7px;color:#555048;white-space:normal}
  .msp-plugin .bd-line-width input{flex:1;min-width:0;accent-color:#127960}
  .msp-plugin .bd-light{padding-top:0}
  .msp-plugin .bd-light .msp-btn{background:#faf9f6;height:25px;line-height:25px}
  .msp-plugin .bd-light .bd-target-group{margin:0}
`
