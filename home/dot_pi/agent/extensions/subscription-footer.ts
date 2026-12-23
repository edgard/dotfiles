import { homedir } from 'node:os'
import type { ExtensionAPI } from '@earendil-works/pi-coding-agent'
import { truncateToWidth, visibleWidth } from '@earendil-works/pi-tui'

const fmt = (n: number) => n < 1000 ? String(n) : n < 1e6 ? `${(n / 1e3).toFixed(1)}k` : `${(n / 1e6).toFixed(2)}M`

export default function (pi: ExtensionAPI) {
  pi.on('session_start', (_, ctx) => {
    if (ctx.mode !== 'tui') return
    ctx.ui.setFooter((tui, theme, data) => {
      const session = ctx.sessionManager
      let cacheKey: string | undefined
      let stats = ''
      return {
        dispose: data.onBranchChange(() => tui.requestRender()),
        invalidate() { cacheKey = undefined },
        render(width) {
          const model = ctx.model
          const key = `${session.getLeafId()}:${model?.contextWindow}`
          if (key !== cacheKey) {
            let input = 0, output = 0, read = 0, write = 0
            for (const e of session.getEntries()) {
              const usage = e.type === 'message' && (e.message.role === 'assistant' || e.message.role === 'toolResult')
                ? e.message.usage : e.type === 'usage' || e.type === 'compaction' || e.type === 'branch_summary' ? e.usage : undefined
              if (!usage) continue
              input += usage.input ?? 0
              output += usage.output ?? 0
              read += usage.cacheRead ?? 0
              write += usage.cacheWrite ?? 0
            }
            const context = ctx.getContextUsage()
            const percent = context?.percent
            const window = context?.contextWindow ?? model?.contextWindow
            const used = `${percent == null ? '?' : percent.toFixed(1) + '%'}${window ? '/' + fmt(window) : ''}`
            stats = [`↑${fmt(input)}`, `↓${fmt(output)}`, read && `R${fmt(read)}`, write && `W${fmt(write)}`,
              theme.fg((percent ?? 0) > 90 ? 'error' : (percent ?? 0) > 70 ? 'warning' : 'dim', used)].filter(Boolean).join(' ')
            cacheKey = key
          }
          const cwd = session.getCwd()
          const home = homedir()
          const path = cwd === home || cwd.startsWith(home + '/') ? '~' + cwd.slice(home.length) : cwd
          const branch = data.getGitBranch()
          const title = [path + (branch ? ` (${branch})` : ''), session.getSessionName()].filter(Boolean).join(' • ')
          const right = [model?.id, model?.reasoning && ctx.thinkingLevel].filter(Boolean).join(' • ')
          const statuses = data.getExtensionStatuses()
          const quota = statuses.get('subscription-usage')
          // A single primary window isn't necessarily 5h.
          const label = quota?.includes('7d -') ? quota : quota?.replace('5h - ', '')
          const full = label?.replaceAll(' - ', ' ').replaceAll('(r in ', '↻').replaceAll(')', '').replaceAll(', ', '  ') ?? ''
          const compact = full.replace(/ ↻[0-9dhms]+/g, '')
          const prefix = theme.fg('dim', stats)
          const room = width - visibleWidth(prefix) - 2
          const usage = [full, compact].find(text => visibleWidth(text) + visibleWidth(right) + 2 <= room) ??
            (visibleWidth(full) <= room ? full : compact)
          const left = usage ? `${prefix}  ${usage}` : prefix
          const gap = width - visibleWidth(left) - visibleWidth(right)
          const lines = [theme.fg('dim', title.replace(/[\x00-\x1f]/g, ' ')), left + (gap >= 2 ? ' '.repeat(gap) + theme.fg('dim', right) : '')]
          const other = [...statuses].filter(([key]) => key !== 'subscription-usage').map(([, text]) => text).join(' ')
          if (other) lines.push(other)
          return lines.map(line => truncateToWidth(line.replace(/[\r\n\t]/g, ' '), width))
        },
      }
    })
  })
}
