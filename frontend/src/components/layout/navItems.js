const paths = {
  dashboard: 'M3 3h8v8H3zM13 3h8v5h-8zM13 10h8v11h-8zM3 13h8v8H3z',
  map: 'M3 5l6-2 6 2 6-2v14l-6 2-6-2-6 2zm6-2v14m6-12v14',
  maintenance: 'M14 6a5 5 0 01-6 6l-5 7a2 2 0 103 3l7-5a5 5 0 016-6l-3 3-4-4z',
  schedule: 'M4 4h16v17H4zM8 2v4m8-4v4M4 9h16',
  ai: 'M12 2l1.5 6.5L20 10l-6.5 1.5L12 18l-1.5-6.5L4 10l6.5-1.5zM5 16l.7 2.3L8 19l-2.3.7L5 22l-.7-2.3L2 19l2.3-.7z',
  reports: 'M4 20V9h4v11zm6 0V4h4v16zm6 0v-7h4v7z',
  settings: 'M12 8a4 4 0 100 8 4 4 0 000-8zm0-6v3m0 14v3M2 12h3m14 0h3M4.9 4.9L7 7m10 10l2.1 2.1m0-14.2L17 7M7 17l-2.1 2.1',
  conflicts: 'M12 3L2 21h20zm0 6v5m0 3v.1',
  approvals: 'M4 12l5 5L20 6',
  data: 'M4 5c0-3 16-3 16 0s-16 3-16 0zm0 0v7c0 3 16 3 16 0V5m-16 7v7c0 3 16 3 16 0v-7',
}

const item = (label, path, icon) => ({ label, path, icon: paths[icon] })

export const NAV_GROUPS = [
  {
    label: 'Primary',
    items: [
      item('Dashboard', '/dashboard', 'dashboard'),
      item('Live Map', '/operations', 'map'),
      item('Maintenance', '/maintenance', 'maintenance'),
      item('Scheduling', '/scheduling', 'schedule'),
      item('AI Insights', '/prioritisation', 'ai'),
      item('Reports', '/reports', 'reports'),
      item('Settings', '/settings', 'settings'),
    ],
  },
  {
    label: 'Planning & governance',
    items: [
      item('Conflicts', '/conflicts', 'conflicts'),
      item('Approvals', '/approvals', 'approvals'),
      item('Data & Simulation', '/data-simulation', 'data'),
    ],
  },
]

export const NAV_ITEMS = NAV_GROUPS.flatMap((group) => group.items)
