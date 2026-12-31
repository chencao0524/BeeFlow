() => {
  if (location.origin !== 'https://www.douyin.com' || location.pathname !== '/user/self')
    return {state:'wrong_page'}
  const selected = Array.from(document.querySelectorAll('[role=tab][aria-selected=true]'), t=>t.innerText.trim())
  const list = document.querySelector('[data-e2e="user-favorite-list"]')
  if (!list || !selected.includes('收藏') || !selected.includes('视频'))
    return {state:'open_favorites'}
  const rows=[]
  for (const a of list.querySelectorAll('a[href^="/video/"]')) {
    const id = a.pathname.match(/^\/video\/([1-9]\d{15,19})$/)?.[1]
    if (!id || a.origin !== location.origin) continue
    const [likes,...lines] = a.innerText.trim().split('\n')
    const alt = a.querySelector('img')?.alt || ''
    const author = alt.includes('：') ? alt.split('：')[0] : ''
    rows.push({id,author,caption:lines.join(' ').trim(),likes})
  }
  const end=list.innerText.trim().endsWith('暂时没有更多了')
  return {state:rows.length ? 'ok':'unconfirmed',rows,
          complete:end && rows.length===list.querySelectorAll('li').length}
}
