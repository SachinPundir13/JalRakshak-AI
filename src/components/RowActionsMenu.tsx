import { useEffect, useRef, useState } from 'react'
import { Eye, MoreHorizontal, Pencil, Trash2 } from 'lucide-react'

type Props = {
  label: string
  onView: () => void
  onEdit?: () => void
  onDelete?: () => void
}

const itemStyle: React.CSSProperties = {
  display: 'flex', alignItems: 'center', gap: 8, width: '100%', padding: '8px 12px',
  background: 'none', border: 0, font: 'inherit', fontSize: 14, textAlign: 'left', cursor: 'pointer',
}

export function RowActionsMenu({ label, onView, onEdit, onDelete }: Props) {
  const [pos, setPos] = useState<{ top: number; left: number } | null>(null)
  const buttonRef = useRef<HTMLButtonElement>(null)
  const menuRef = useRef<HTMLDivElement>(null)
  const open = pos !== null

  useEffect(() => {
    if (!open) return
    const close = () => setPos(null)
    const onDown = (e: MouseEvent) => {
      const target = e.target as Node
      if (menuRef.current?.contains(target) || buttonRef.current?.contains(target)) return
      close()
    }
    const onKey = (e: KeyboardEvent) => { if (e.key === 'Escape') close() }
    document.addEventListener('mousedown', onDown)
    document.addEventListener('keydown', onKey)
    window.addEventListener('scroll', close, true)
    window.addEventListener('resize', close)
    return () => {
      document.removeEventListener('mousedown', onDown)
      document.removeEventListener('keydown', onKey)
      window.removeEventListener('scroll', close, true)
      window.removeEventListener('resize', close)
    }
  }, [open])

  const toggle = () => {
    if (open) { setPos(null); return }
    const rect = buttonRef.current?.getBoundingClientRect()
    if (!rect) return
    // Fixed positioning so the menu is never clipped by the table's scroll container.
    setPos({ top: rect.bottom + 4, left: Math.max(8, rect.right - 180) })
  }

  const run = (action?: () => void) => () => { setPos(null); action?.() }

  return (
    <>
      <button
        ref={buttonRef}
        className="more-btn"
        aria-label={`Actions for ${label}`}
        aria-haspopup="menu"
        aria-expanded={open}
        onClick={toggle}
      >
        <MoreHorizontal size={16} />
      </button>
      {open && pos && (
        <div
          ref={menuRef}
          role="menu"
          style={{
            position: 'fixed', top: pos.top, left: pos.left, width: 180, zIndex: 90,
            background: '#fff', border: '1px solid #e2e8f0', borderRadius: 10,
            boxShadow: '0 10px 30px rgba(0,0,0,.15)', padding: 4,
          }}
        >
          <button role="menuitem" style={itemStyle} onClick={run(onView)}><Eye size={15} /> View details</button>
          {onEdit && <button role="menuitem" style={itemStyle} onClick={run(onEdit)}><Pencil size={15} /> Edit details</button>}
          {onDelete && <button role="menuitem" style={{ ...itemStyle, color: '#dc2626' }} onClick={run(onDelete)}><Trash2 size={15} /> Delete report</button>}
        </div>
      )}
    </>
  )
}