import { useEffect, useId, useRef, useState } from 'react'
import type { FormEvent, KeyboardEvent } from 'react'
import { searchStocks } from '../services/api'
import type { SearchItem } from '../types/stock'

export function StockSearch({ onSelect }: { onSelect: (symbol: string) => void }) {
  const [query, setQuery] = useState('')
  const [open, setOpen] = useState(false)
  const [results, setResults] = useState<SearchItem[]>([])
  const [status, setStatus] = useState('输入股票代码、名称或拼音别名')
  const [loading, setLoading] = useState(false)
  const [failed, setFailed] = useState(false)
  const [active, setActive] = useState(-1)
  const [retry, setRetry] = useState(0)
  const root = useRef<HTMLDivElement>(null)
  const input = useRef<HTMLInputElement>(null)
  const requestId = useRef(0)
  const listId = useId()
  const enterPending = useRef(false)
  const composing = useRef(false)

  function choose(symbol: string) {
    enterPending.current = false
    setOpen(false)
    input.current?.blur()
    onSelect(symbol)
  }

  useEffect(() => {
    const id = ++requestId.current
    const controller = new AbortController()
    const term = query.trim()
    setResults([])
    setFailed(false)
    setActive(-1)
    if (!term) {
      setLoading(false)
      setStatus('输入股票代码、名称或拼音别名')
      return () => controller.abort()
    }
    setLoading(true)
    setStatus('正在搜索…')
    const timer = window.setTimeout(() => {
      searchStocks(term, controller.signal).then(items => {
        if (controller.signal.aborted || id !== requestId.current) return
        setResults(items)
        setLoading(false)
        setActive(items.length ? 0 : -1)
        setStatus(items.length ? '' : /^[A-Za-z\d]+$/.test(term)
          ? '代码无效或暂不支持，请输入 A 股代码或境内指数代码。' : '没有找到匹配标的，请尝试代码或其他名称。')
        if (enterPending.current && items.length) choose(items[0].symbol)
        enterPending.current = false
      }).catch((error: unknown) => {
        if (controller.signal.aborted || id !== requestId.current) return
        setLoading(false)
        enterPending.current = false
        setFailed(true)
        setStatus(error instanceof Error ? error.message : '搜索失败，请重试。')
      })
    }, 280)
    return () => { window.clearTimeout(timer); controller.abort() }
    // The parent passes a stable onSelect callback, so only query/retry restarts a search.
  }, [query, retry])

  useEffect(() => {
    function dismiss(event: PointerEvent) {
      if (!root.current?.contains(event.target as Node)) { setOpen(false); enterPending.current = false }
    }
    document.addEventListener('pointerdown', dismiss)
    return () => document.removeEventListener('pointerdown', dismiss)
  }, [])

  useEffect(() => {
    if (open && active >= 0) document.getElementById(`${listId}-${active}`)?.scrollIntoView({ block: 'nearest' })
  }, [open, active, listId, results])

  function submit(event: FormEvent) {
    event.preventDefault()
    if (composing.current) return
    setOpen(true)
    if (loading) { enterPending.current = true; return }
    const selected = results[active < 0 ? 0 : active]
    if (selected) choose(selected.symbol)
  }

  function keyDown(event: KeyboardEvent<HTMLInputElement>) {
    if (event.nativeEvent.isComposing) return
    if (event.key === 'Escape') { setOpen(false); enterPending.current = false; return }
    if (event.key === 'ArrowDown' || event.key === 'ArrowUp') {
      event.preventDefault()
      setOpen(true)
      if (results.length) setActive(index => (index + (event.key === 'ArrowDown' ? 1 : -1) + results.length) % results.length)
    }
  }

  return <div className="stock-search" ref={root}>
    <form onSubmit={submit} role="search" className="search-form">
      <svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.6" aria-hidden="true"><circle cx="10.5" cy="10.5" r="6.5" /><path d="m16 16 4.5 4.5" /></svg>
      <input ref={input} role="combobox" aria-label="股票代码或名称" aria-autocomplete="list"
        aria-expanded={open} aria-controls={open ? listId : undefined} aria-activedescendant={open && results[active] ? `${listId}-${active}` : undefined}
        placeholder="搜索 A 股 / 指数" autoComplete="off" maxLength={40} value={query}
        onCompositionStart={() => { composing.current = true }} onCompositionEnd={() => { composing.current = false }}
        onFocus={() => setOpen(true)} onChange={event => { requestId.current++; enterPending.current = false; setQuery(event.target.value); setLoading(true); setResults([]); setActive(-1); setFailed(false); setOpen(true) }}
        onKeyDown={keyDown} />
      <button type="submit" aria-label="查询股票" className="search-submit">{loading ? <span className="spinner" aria-hidden="true" /> : '↵'}</button>
    </form>
    {open && <div className="search-dropdown" data-state={loading ? 'loading' : failed ? 'error' : results.length ? 'results' : query.trim() ? 'empty' : 'idle'}>
      <div className="search-caption">A 股与境内指数 <span>模拟数据</span></div>
      <ul id={listId} role="listbox" aria-label="搜索建议" aria-busy={loading}>
        {results.map((item, index) => <li key={item.symbol} id={`${listId}-${index}`} role="option" aria-selected={index === active}
          onPointerMove={() => setActive(index)}>
          <button type="button" tabIndex={-1} onClick={() => choose(item.symbol)}>
            <span className="search-result-name">{item.name}<small>{item.exchange} · {item.market === 'INDEX' ? '指数' : 'A 股'}</small></span>
            <span className="search-result-code mono">{item.symbol}</span>
          </button>
        </li>)}
      </ul>
      {status && <p role="status" className="search-status"><span className="state-icon" aria-hidden="true">{loading ? <span className="spinner" /> : failed ? '!' : query.trim() ? '∅' : '⌕'}</span><span><strong>{loading ? '正在查找标的' : failed ? '搜索暂不可用' : query.trim() ? '未找到标的' : '搜索市场'}</strong>{status}</span></p>}
      {!loading && !results.length && query.trim() && <button className="text-button search-retry" onClick={() => setRetry(value => value + 1)}>重新搜索</button>}
      <div className="search-hint">↑ ↓ 选择 <span>Enter 确认 · Esc 关闭</span></div>
    </div>}
  </div>
}
