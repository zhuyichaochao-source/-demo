// Camera-only bookmarks, scoped to the lifetime of each open structure.
export function mountBookmarks(parent, api) {
  const models = new WeakMap()
  function button(host, label, click) {
    const el = document.createElement('button')
    el.type = 'button'
    el.textContent = label
    el.onclick = click
    host.append(el)
    return el
  }
  const save = button(parent, '＋ 保存当前视角', async () => {
    const key = api.modelKey
    save.disabled = true
    error.hidden = true
    try {
      await api.ready()
      if (!key || key !== api.modelKey) return
      const view = api.getView().slice()
      const source = api.capture()
      const thumb = document.createElement('canvas')
      thumb.width = 100
      thumb.height = 64
      const scale = Math.min(100 / source.width, 64 / source.height)
      const w = source.width * scale, h = source.height * scale
      thumb.getContext('2d').drawImage(source, (100-w)/2, (64-h)/2, w, h)
      thumb.style.cssText = 'width:50px;height:32px;flex:none'
      thumb.setAttribute('aria-hidden', 'true')
      const list = models.get(key) || { items: [], serial: 0 }
      list.items.unshift({ name: '视角 ' + ++list.serial, view, thumb })
      models.set(key, list)
      refresh()
    } catch {
      error.hidden = false
    } finally {
      save.disabled = !api.modelKey
    }
  })
  save.title = '保存在当前页面，仅恢复相机位置、方向和缩放'
  const error = document.createElement('small')
  error.setAttribute('role', 'status')
  error.textContent = '无法保存视角，请等待结构显示后重试。'
  parent.append(error)

  function addRow(list, item) {
    const row = document.createElement('div')
    row.className = 'pv-row'
    row.style.flexWrap = 'nowrap'
    parent.append(row)
    const restore = button(row, '', () => {
      api.stopSpin?.()
      api.setView(item.view.slice())
    })
    restore.style.cssText = 'display:flex;align-items:center;gap:6px;flex:1;min-width:0;padding-left:2px'
    const name = document.createElement('span')
    name.style.cssText = 'overflow:hidden;text-overflow:ellipsis'
    restore.append(item.thumb, name)
    const rename = button(row, '改名', () => {
      const input = document.createElement('input')
      input.value = item.name
      input.maxLength = 48
      input.setAttribute('aria-label', '视角名称')
      input.style.cssText = 'flex:1;min-width:0;text-align:left'
      input.onkeydown = e => {
        e.stopPropagation()
        if (e.isComposing) return
        if (e.key === 'Escape') input.value = item.name
        if (e.key === 'Escape' || e.key === 'Enter') {
          e.preventDefault()
          input.blur()
          rename.focus()
        }
      }
      input.onblur = () => {
        if (input.value.trim() && item.name !== input.value.trim()) {
          item.name = input.value.trim()
          item.renamed = true
        }
        updateName()
        input.replaceWith(restore)
      }
      restore.replaceWith(input)
      input.focus()
      input.select()
    })
    const remove = button(row, '删除', () => {
      list.items.splice(list.items.indexOf(item), 1)
      row.remove()
    })
    rename.style.flex = remove.style.flex = 'none'
    function updateName() {
      name.translate = !item.renamed
      name.textContent = item.name
      restore.title = '恢复视角 · ' + item.name
      rename.setAttribute('aria-label', '改名 · ' + item.name)
      remove.setAttribute('aria-label', '删除 · ' + item.name)
    }
    updateName()
  }

  function refresh() {
    parent.replaceChildren(save, error)
    save.disabled = !api.modelKey
    error.hidden = true
    const list = models.get(api.modelKey)
    if (list) for (const item of list.items) addRow(list, item)
  }
  refresh()
  return refresh
}
