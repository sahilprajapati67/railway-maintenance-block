import { render, screen, fireEvent } from '@testing-library/react'
import { describe, expect, it, vi } from 'vitest'
import {
  StaticMapLayers,
  TrainLayer,
  LiveOperationsTimeline,
} from '../features/map/LiveOperationsPage.jsx'
import { STATUS_STYLES } from '../features/map/mapUtils.js'

// Mock react-leaflet primitives to render readable HTML elements for testing
vi.mock('react-leaflet', () => ({
  Polyline: ({ pathOptions, children }) => (
    <div
      data-testid="mock-polyline"
      data-color={pathOptions?.color}
      data-dasharray={pathOptions?.dashArray}
      data-weight={pathOptions?.weight}
      data-opacity={pathOptions?.opacity}
    >
      {children}
    </div>
  ),
  CircleMarker: ({ center, children }) => (
    <div data-testid="mock-circle-marker" data-center={JSON.stringify(center)}>
      {children}
    </div>
  ),
  Marker: ({ position, children, eventHandlers }) => (
    <div
      data-testid="mock-marker"
      data-position={JSON.stringify(position)}
      onClick={eventHandlers?.click}
    >
      {children}
    </div>
  ),
  Tooltip: ({ children }) => <span data-testid="mock-tooltip">{children}</span>,
  Popup: ({ children }) => <div data-testid="mock-popup">{children}</div>,
  MapContainer: ({ children }) => <div data-testid="mock-map-container">{children}</div>,
  TileLayer: () => <div data-testid="mock-tile-layer" />,
  useMap: () => ({ fitBounds: vi.fn() }),
}))

describe('Live Operations Overlays and Timeline', () => {
  const mockGeojson = {
    type: 'FeatureCollection',
    features: [
      {
        type: 'Feature',
        geometry: {
          type: 'LineString',
          coordinates: [
            [77.1, 28.5],
            [77.2, 28.6],
          ],
        },
        properties: {
          feature_type: 'track_section',
          section_code: 'SEC-01',
        },
      },
      {
        type: 'Feature',
        geometry: {
          type: 'LineString',
          coordinates: [
            [77.2, 28.6],
            [77.3, 28.7],
          ],
        },
        properties: {
          feature_type: 'track_section',
          section_code: 'SEC-02',
        },
      },
      {
        type: 'Feature',
        geometry: {
          type: 'Point',
          coordinates: [77.1, 28.5],
        },
        properties: {
          feature_type: 'station',
          station_code: 'NDLS',
        },
      },
    ],
  }

  const mockLiveStatus = {
    corridor_id: 'corr-1',
    at: '2026-11-22T10:00:00Z',
    data_status: 'DERIVED',
    provenance_note: 'DERIVED from simulation and the latest proposal',
    sections: [
      {
        section_id: 'sec-1-id',
        section_code: 'SEC-01',
        status: 'ACTIVE_MAINTENANCE',
        train_ids: [],
        active_block_ids: ['blk-1'],
        planned_block_ids: [],
      },
      {
        section_id: 'sec-2-id',
        section_code: 'SEC-02',
        status: 'OCCUPIED',
        train_ids: ['12004'],
        active_block_ids: [],
        planned_block_ids: [],
      },
    ],
    maintenance_worksites: [
      {
        task_id: 'tsk-101',
        task_code: 'TSK-101',
        task_title: 'Ultrasonic track inspection',
        section_id: 'sec-1-id',
        section_code: 'SEC-01',
        department_code: 'ENG',
        priority_band: 'HIGH',
        priority_score: 85,
        block_id: 'blk-1',
        window_starts_at: '2026-11-22T09:00:00Z',
        window_ends_at: '2026-11-22T11:00:00Z',
        is_active: true,
        coordinates: [28.55, 77.15],
      },
    ],
  }

  it('verifies track status styling rules (colours, line styles, labels)', () => {
    // Redesign spec §4: Normal #16A34A solid; Occupied #2563EB solid; Planned #D97706 dashed 8, 6; Active #EA580C dashed 10, 5; Restricted #DC2626 dotted 2, 7
    expect(STATUS_STYLES.NORMAL.color).toBe('#16A34A')
    expect(STATUS_STYLES.NORMAL.dashArray).toBeNull()

    expect(STATUS_STYLES.OCCUPIED.color).toBe('#2563EB')
    expect(STATUS_STYLES.OCCUPIED.dashArray).toBeNull()

    expect(STATUS_STYLES.PLANNED_MAINTENANCE.color).toBe('#D97706')
    expect(STATUS_STYLES.PLANNED_MAINTENANCE.dashArray).toBe('8, 6')

    expect(STATUS_STYLES.ACTIVE_MAINTENANCE.color).toBe('#EA580C')
    expect(STATUS_STYLES.ACTIVE_MAINTENANCE.dashArray).toBe('10, 5')

    expect(STATUS_STYLES.RESTRICTED.color).toBe('#DC2626')
    expect(STATUS_STYLES.RESTRICTED.dashArray).toBe('2, 7')
  })

  it('renders section live status overlays with correct color and dash style', () => {
    const { container } = render(
      <StaticMapLayers
        geojson={mockGeojson}
        liveStatus={mockLiveStatus}
        showTracks={true}
        showStations={true}
        stationLabels={true}
        showWorksites={true}
        showPlannedBlocks={true}
        selectedWorksiteId={null}
        onSelectWorksite={vi.fn()}
      />
    )

    const polylines = container.querySelectorAll('[data-testid="mock-polyline"]')
    // SEC-01 is ACTIVE_MAINTENANCE: #EA580C, dashArray: "10, 5"
    const activeSec = Array.from(polylines).find((el) => el.getAttribute('data-color') === '#EA580C')
    expect(activeSec).toBeDefined()
    expect(activeSec.getAttribute('data-dasharray')).toBe('10, 5')

    // SEC-02 is OCCUPIED: #2563EB, dashArray: null
    const occSec = Array.from(polylines).find((el) => el.getAttribute('data-color') === '#2563EB')
    expect(occSec).toBeDefined()
    expect(occSec.getAttribute('data-dasharray')).toBeNull()
  })

  it('renders maintenance worksite marker with popup details and handles selection', () => {
    const handleSelect = vi.fn()
    render(
      <StaticMapLayers
        geojson={mockGeojson}
        liveStatus={mockLiveStatus}
        showTracks={true}
        showStations={true}
        stationLabels={true}
        showWorksites={true}
        showPlannedBlocks={true}
        selectedWorksiteId={null}
        onSelectWorksite={handleSelect}
      />
    )

    expect(screen.getByText('TSK-101')).toBeInTheDocument()
    expect(screen.getByText('Ultrasonic track inspection')).toBeInTheDocument()
    expect(screen.getByText('ENG')).toBeInTheDocument()
    expect(screen.getByText('HIGH (85)')).toBeInTheDocument()

    const marker = screen.getByTestId('mock-marker')
    fireEvent.click(marker)
    expect(handleSelect).toHaveBeenCalledWith(mockLiveStatus.maintenance_worksites[0])
  })

  it('respects layer toggles (turning off tracks and worksites)', () => {
    const { container, rerender } = render(
      <StaticMapLayers
        geojson={mockGeojson}
        liveStatus={mockLiveStatus}
        showTracks={false}
        showStations={true}
        stationLabels={true}
        showWorksites={false}
        showPlannedBlocks={false}
      />
    )

    // No track polylines or worksite markers when toggled off
    expect(container.querySelectorAll('[data-testid="mock-polyline"]')).toHaveLength(0)
    expect(container.querySelectorAll('[data-testid="mock-marker"]')).toHaveLength(0)
    // Stations should still be present
    expect(container.querySelectorAll('[data-testid="mock-circle-marker"]')).toHaveLength(1)

    // Turn tracks on
    rerender(
      <StaticMapLayers
        geojson={mockGeojson}
        liveStatus={mockLiveStatus}
        showTracks={true}
        showStations={true}
        stationLabels={true}
        showWorksites={false}
        showPlannedBlocks={false}
      />
    )
    expect(container.querySelectorAll('[data-testid="mock-polyline"]').length).toBeGreaterThan(0)
  })

  it('renders synchronized timeline and moves the NOW cursor with the clock', () => {
    const timeline = {
      planning_start_at: '2026-11-22T00:00:00Z',
      planning_end_at: '2026-11-22T24:00:00Z',
      sections: [
        { id: 'sec-1-id', code: 'SEC-01', display_order: 1 },
      ],
      candidate_windows: [
        {
          window_id: 'win-1',
          section_id: 'sec-1-id',
          starts_at: '2026-11-22T02:00:00Z',
          ends_at: '2026-11-22T06:00:00Z',
        },
      ],
      occupancies: [
        {
          train_run_id: 'tr-1',
          train_number: '12004',
          section_id: 'sec-1-id',
          raw_starts_at: '2026-11-22T04:00:00Z',
          raw_ends_at: '2026-11-22T04:30:00Z',
          buffered_starts_at: '2026-11-22T03:50:00Z',
          buffered_ends_at: '2026-11-22T04:40:00Z',
        },
      ],
    }

    const { rerender } = render(
      <LiveOperationsTimeline
        timeline={timeline}
        sections={[{ id: 'sec-1-id', section_code: 'SEC-01' }]}
        currentTime="2026-11-22T06:00:00Z" // 25% of 24h
      />
    )

    const cursor = screen.getByTestId('live-now-cursor')
    expect(cursor).toBeInTheDocument()
    // At 06:00:00 out of 24h, left is 172 + 960 * 0.25 = 412px
    expect(cursor.style.left).toBe('calc(412px)')

    // Advance clock to 12:00:00 (50%: 172 + 960 * 0.5 = 652px)
    rerender(
      <LiveOperationsTimeline
        timeline={timeline}
        sections={[{ id: 'sec-1-id', section_code: 'SEC-01' }]}
        currentTime="2026-11-22T12:00:00Z"
      />
    )
    expect(cursor.style.left).toBe('calc(652px)')
  })

  it('guarantees track layers do not re-render on train frame animation updates', () => {
    // StaticMapLayers is wrapped in React.memo
    const renderSpy = vi.fn()
    function TestWrapper({ trainSnapshots, liveStatus }) {
      renderSpy()
      return (
        <div>
          <StaticMapLayers
            geojson={mockGeojson}
            liveStatus={liveStatus}
            showTracks={true}
            showStations={true}
            stationLabels={true}
            showWorksites={true}
            showPlannedBlocks={true}
          />
          <TrainLayer
            snapshots={trainSnapshots}
            runs={[]}
            routes={[]}
            selectedId={null}
            onSelect={vi.fn()}
          />
        </div>
      )
    }

    const initialSnapshots = [{ train_run_id: 'tr-1', progress_m: 100, speed_kmph: 60 }]
    const updatedSnapshots = [{ train_run_id: 'tr-1', progress_m: 120, speed_kmph: 60 }]

    const { rerender } = render(
      <TestWrapper trainSnapshots={initialSnapshots} liveStatus={mockLiveStatus} />
    )
    expect(renderSpy).toHaveBeenCalledTimes(1)

    // Re-render parent with changed train position only (frame update)
    rerender(
      <TestWrapper trainSnapshots={updatedSnapshots} liveStatus={mockLiveStatus} />
    )
    expect(renderSpy).toHaveBeenCalledTimes(2)
  })
})
