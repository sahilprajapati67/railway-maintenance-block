/** @type {import('tailwindcss').Config} */
export default {
  content: [
    './index.html',
    './src/**/*.{js,jsx}',
  ],
  theme: {
    extend: {
      // ── RailSync Design Tokens (04_UI_UX_DESIGN_SPEC §11) ────────────────
      colors: {
        'rs-bg':        '#0B1220',   // app background
        'rs-sidebar':   '#0F172A',   // sidebar
        'rs-surface':   '#111C2E',   // card / panel surface
        'rs-elevated':  '#172338',   // elevated surface (modals, drawers)
        'rs-border':    '#26354B',   // border
        'rs-text':      '#E8EEF7',   // primary text
        'rs-muted':     '#91A0B7',   // secondary text
        'rs-cyan':      '#22D3EE',   // accent cyan (active route, selected train)
        'rs-blue':      '#3B82F6',   // accent blue
        'rs-green':     '#22C55E',   // success / available
        'rs-amber':     '#F59E0B',   // warning / planned maintenance
        'rs-red':       '#EF4444',   // danger / conflict
        'rs-violet':    '#A78BFA',   // AI accent
      },
      fontFamily: {
        sans: ['Inter', 'system-ui', '-apple-system', 'sans-serif'],
      },
      fontSize: {
        // Tabular numerals for IDs, times and KPIs (04_UI_UX_DESIGN_SPEC §11)
        'page-heading': ['26px', { lineHeight: '1.3', fontWeight: '600' }],
        'card-heading': ['14px', { lineHeight: '1.4', fontWeight: '500' }],
        'dense':        ['13px', { lineHeight: '1.4' }],
      },
      boxShadow: {
        'rs': '0 1px 3px 0 rgba(0,0,0,0.4)',
        'rs-md': '0 4px 12px 0 rgba(0,0,0,0.5)',
      },
    },
  },
  plugins: [],
}
