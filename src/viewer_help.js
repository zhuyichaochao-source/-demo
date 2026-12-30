// Use complete, reversible sentences for help. Mol* splits its paragraphs at
// icons and emphasis tags, so translating individual text nodes loses context.
import {createElement as h,cloneElement} from 'react'
import {LeftPanelControls} from 'molstar/lib/mol-plugin-ui/left-panel'
import {HelpGroup,HelpText,ViewportHelpContent} from 'molstar/lib/mol-plugin-ui/viewport/help'

const groups=[
  ['Common gestures','常用手势',
    '左键拖动时，单个结构绕自身中心旋转，多个结构绕所选结构的共同中心旋转。在「作用范围」选择一个或全部结构。载入三个及以上结构时，可展开「多选结构」自由勾选。滚轮缩放，中键拖动平移整个画面。右键拖动或按住 Ctrl 拖动左键也可平移。',
    'Left-drag to rotate one structure about its center or a group about its shared center. Choose one or all under Apply to. With three or more structures, open Select multiple to choose any subset. Scroll to zoom. Middle-drag, right-drag or Ctrl-left-drag to pan the entire scene.'],
  ['Inline Help','内嵌帮助',
    '将鼠标悬停在控件上可查看提示。有问号的控件可以点击问号展开或收起说明。',
    'Hover over a control for a tooltip. Where a question mark appears, click it to show or hide the explanation.'],
  ['Selections','选区',
    '在「工具」中选择原子、残基或链。点击结构或序列进行选择，按住 Shift 可多选。右键点击选区打开操作菜单。按「清除」取消选择并移除标注和测量。',
    'In Tools, choose atoms, residues or chains. Click the structure or sequence to select, or Shift-click to extend the selection. Right-click for actions. Clear removes selections, annotations and measurements.'],
  ['Coloring','配色',
    '整份结构的颜色在右侧「快速样式」的「配色」中设置。局部染色时，先选中原子或残基，再到「工具」里点色块。用「恢复原色」清除局部染色。',
    'Use Color in Quick Styles on the right to color a structure. To color specific atoms or residues, select them and click a swatch in Tools. Reset colors removes local coloring.'],
  ['Representations','表示',
    '在右侧「作用范围」选择一个或全部结构，再用「快速样式」切换丝带、球棍、空间填充或表面。选择全局光照中的「插画」可调节描边粗细。局部显示方式可在选区菜单中更改。',
    'Choose one or all structures under Apply to on the right. In Quick Styles, choose a ribbon, ball and stick, spacefill or surface. Pick Illustrative under Scene lighting to adjust outline width. Use the selection menu for local styles.'],
  ['Surroundings','周围结构',
    '在视图或序列中选择残基或配体，点击顶部「聚焦」查看附近的结构。点击「复位」返回整体视角。',
    'Select a residue or ligand in the viewport or sequence, then click Focus at the top to inspect its surroundings. Reset restores the full view.'],
  ['State Tree','状态树',
    '点击节点名称编辑参数，展开「应用操作」添加表示。眼睛控制整个分支的可见性。删除节点只影响当前场景。',
    'Click a node name to edit its parameters. Expand Apply Action to add a representation. The eye toggles a branch. Deleting a node only affects the current scene.'],
  ['Create an Image','创建图像',
    '点击顶部「导出 PNG」保存当前画面。需要调整图片分辨率时，点击画布右上角的相机图标，在截图设置中选择「分辨率」。',
    'Click Export PNG at the top to save the current view. To choose a resolution, use the camera icon in the upper right of the viewport and select Resolution.'],
  ['Model commands','模型指令',
    '在底部选择模型并输入指令。点击对话图标查看执行记录，按 Ctrl+K 或 ⌘K 打开指令示例。',
    'Choose a model at the bottom and enter a command. Open chat to see the steps. Press Ctrl+K or ⌘K for examples.']
]
const zh=new Map(groups.flatMap(([title,heading,body,en])=>[[title,heading],[en,body]]))
const shortcuts={
  'Rotate around z-axis (roll)':'绕 Z 轴旋转','Move forward':'前进','Move back':'后退','Move left':'左移','Move right':'右移',
  'Roll left':'向左滚转','Roll right':'向右滚转','Pitch up':'向上俯仰','Pitch down':'向下俯仰','Yaw left':'向左偏航','Yaw right':'向右偏航',
  'Boost move':'加速移动','Enable pointer lock':'锁定鼠标指针','Highlight':'高亮','Extend highlight':'扩展高亮',
  'Toggle selection':'切换选择','Toggle extended selection':'扩展选择','Deselect all':'取消全部选择',
  'Representation Focus':'聚焦显示','Representation Focus Add':'添加聚焦目标','Representation Focus Extend':'扩展聚焦范围',
  'Camera center and focus':'居中并聚焦','Camera center and focus (Selection Mode)':'居中并聚焦（选择模式）',
  'Reset camera focus':'重置聚焦','Reset camera focus (Selection Mode)':'重置聚焦（选择模式）',
  'Spin Animation':'自转动画','Rock Animation':'摇摆动画','Toggle Fly Mode':'切换飞行模式','Reset View':'重置视角',
  'Global Illumination':'全局光照','Drag using':'拖动','Scroll using':'滚动','Press':'按下',
  'Hover element using':'悬停高亮','From selected to hovered element along polymer using':'沿聚合物从选中位置高亮至指针处',
  'Click element using':'点击目标','Click on element using':'点击目标','Click on nothing using':'点击空白处',
  'to extend selection along polymer':'沿聚合物扩展选区','Next':'下一个','Previous':'上一个','First':'第一个','Last':'最后一个'
}
const keys={
  'left mouse button':'鼠标左键','right mouse button':'鼠标右键','wheel/middle mouse button':'鼠标中键','mouse hover':'鼠标悬停',
  'control key':'Ctrl','shift key':'Shift','shift left':'左 Shift','meta/command key':'⌘','space':'空格键','three fingers':'三指',
  'arrow up':'↑','arrow down':'↓','arrow left':'←','arrow right':'→','gamepad up':'手柄上键','gamepad down':'手柄下键'
}
export function helpLabel(text,node,language){
  if(!node.parentElement?.closest('.msp-help-text,.msp-control-group-header'))return
  if(zh.has(text))return language==='en'?text:zh.get(text)
  if(!node.parentElement.closest('.msp-help-text'))return
  if(language!=='en'&&Object.hasOwn(shortcuts,text))return shortcuts[text]
  if(node.parentElement.tagName!=='I')return
  // Unsupported controller buttons can leave a dangling "or" in Mol*.
  const parts=text.replace(/ or$/,'').split(' or ')
  const wheel=node.parentElement.previousSibling?.textContent.trim()
  const scroll=wheel==='Scroll using'||wheel==='滚动'
  return parts.map(part=>part.split(' + ').map(key=>{
    if(key==='wheel/middle mouse button')return language==='en'?(scroll?'mouse wheel':'middle mouse button'):(scroll?'滚轮':'鼠标中键')
    if(key.length===1)return key.toUpperCase()
    return language==='en'?key:keys[key]??key
  }).join(' + ')).join(language==='en'?' or ':' 或 ')
}

export class ViewerLeftPanel extends LeftPanelControls{
  constructor(...args){
    super(...args)
    const help=this.tabs.help
    const section=title=>h('div',{className:'msp-simple-help-section',key:title},title)
    const topic=([title,,,body])=>h(HelpGroup,{key:title,header:title},h(HelpText,null,body))
    this.tabs.help=cloneElement(help,{},help.props.children[0],
      h('div',null,section('Interface Controls'),groups.slice(0,6).map(topic),
        section('How-to Guides'),groups.slice(6).map(topic),
        section('Mouse Controls'),h(ViewportHelpContent)))
  }
}
