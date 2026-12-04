import { useEffect, useRef, useState } from 'react'
import {
  Activity,
  ArrowDownRight,
  ArrowUpRight,
  Boxes,
  CircleAlert,
  LogOut,
  Network,
  Plus,
  RefreshCw,
  Router,
  Search,
  Server,
} from 'lucide-react'
import {
  ApiError,
  type AuthUser,
  type AuthenticatedApiClient,
  type Device,
  type DeviceStatus,
  type DeviceType,
} from './api'
import DeviceForm from './DeviceForm'
import './dashboard.css'

type InventoryState =
  | { kind: 'loading' }
  | { kind: 'error' }
  | { kind: 'ready'; devices: Device[]; updatedAt: Date }

type AnalyticsState =
  | { kind: 'loading' }
  | { kind: 'error' }
  | { kind: 'ready'; data: import('./api').DeviceAnalytics }

type Props = {
  api: AuthenticatedApiClient
  user: AuthUser
  onLogout: () => void
}

function Dashboard({ api, user, onLogout }: Props) {
  const [inventory, setInventory] = useState<InventoryState>({ kind: 'loading' })
  const [refresh, setRefresh] = useState(0)
  const [showForm, setShowForm] = useState(false)
  const [success, setSuccess] = useState('')
  const [search, setSearch] = useState('')
  const [status, setStatus] = useState<DeviceStatus | ''>('')
  const [deviceType, setDeviceType] = useState<DeviceType | ''>('')
  const [filteredInventory, setFilteredInventory] = useState<InventoryState>({ kind: 'loading' })
  const [analytics, setAnalytics] = useState<AnalyticsState>({ kind: 'loading' })
  const [writeError, setWriteError] = useState('')
  const [statusDrafts, setStatusDrafts] = useState<Record<string, DeviceStatus>>({})
  const [updatingIds, setUpdatingIds] = useState<string[]>([])
  const writeRequests = useRef(new Set<AbortController>())
  const hasFilters = Boolean(search.trim() || status || deviceType)

  useEffect(() => {
    const controller = new AbortController()

    async function loadDevices() {
      setInventory({ kind: 'loading' })
      try {
        const devices = await api.listDevices(controller.signal)
        if (!controller.signal.aborted) setInventory({ kind: 'ready', devices, updatedAt: new Date() })
      } catch {
        if (!controller.signal.aborted) setInventory({ kind: 'error' })
      }
    }

    void loadDevices()
    return () => controller.abort()
  }, [api, refresh])

  useEffect(() => {
    const controller = new AbortController()

    async function loadAnalytics() {
      setAnalytics({ kind: 'loading' })
      try {
        const data = await api.getDeviceAnalytics(controller.signal)
        if (!controller.signal.aborted) setAnalytics({ kind: 'ready', data })
      } catch {
        if (!controller.signal.aborted) setAnalytics({ kind: 'error' })
      }
    }

    void loadAnalytics()
    return () => controller.abort()
  }, [api, refresh])

  useEffect(() => {
    if (!hasFilters) return
    const controller = new AbortController()

    async function loadFilteredDevices() {
      setFilteredInventory({ kind: 'loading' })
      try {
        const devices = await api.listDevices(controller.signal, { search, status, device_type: deviceType })
        if (!controller.signal.aborted) setFilteredInventory({ kind: 'ready', devices, updatedAt: new Date() })
      } catch {
        if (!controller.signal.aborted) setFilteredInventory({ kind: 'error' })
      }
    }

    void loadFilteredDevices()
    return () => controller.abort()
  }, [api, search, status, deviceType, hasFilters, refresh])

  useEffect(() => () => {
    for (const controller of writeRequests.current) controller.abort()
    writeRequests.current.clear()
  }, [])

  async function saveDeviceStatus(device: Device) {
    const nextStatus = statusDrafts[device.device_id] ?? device.status
    if (nextStatus === device.status) return
    const controller = new AbortController()
    writeRequests.current.add(controller)
    setUpdatingIds((ids) => [...ids, device.device_id])
    setWriteError('')
    try {
      await api.updateDeviceStatus(device.device_id, nextStatus, controller.signal)
      if (!controller.signal.aborted) {
        setStatusDrafts((drafts) => {
          const next = { ...drafts }
          delete next[device.device_id]
          return next
        })
        setRefresh((current) => current + 1)
      }
    } catch (failure) {
      if (!controller.signal.aborted) {
        setWriteError(failure instanceof ApiError && failure.status === 403
          ? 'Your account does not have permission to change device status.'
          : failure instanceof ApiError && failure.status === 422
            ? 'The status value was rejected. Refresh and try again.'
            : 'Could not update device status. Please try again.')
      }
    } finally {
      writeRequests.current.delete(controller)
      if (!controller.signal.aborted) {
        setUpdatingIds((ids) => ids.filter((id) => id !== device.device_id))
      }
    }
  }

  const devices = inventory.kind === 'ready' ? inventory.devices : []
  const displayedInventory = hasFilters ? filteredInventory : inventory
  const displayedDevices = displayedInventory.kind === 'ready' ? displayedInventory.devices : []
  const onlineCount = devices.filter((device) => device.status === 'online').length
  const offlineCount = devices.filter((device) => device.status === 'offline').length
  const value = (count: number) => inventory.kind === 'ready' ? count : '--'

  return (
    <div className="app-shell">
      <aside className="sidebar">
        <div className="brand">
          <div className="brand-mark"><Activity size={21} strokeWidth={2.2} /></div>
          <div><h1>NetPulse</h1><span>NETWORK OPERATIONS</span></div>
        </div>
        <div className="side-section-label">WORKSPACE</div>
        <div className="side-active" aria-current="page"><Boxes size={17} /> Inventory <span>01</span></div>
        <div className="side-bottom"><span className="side-dot" /> Operations workspace</div>
      </aside>

      <div className="workspace">
        <header className="topbar">
          <div className="breadcrumbs"><span>Workspace</span><span className="separator">/</span><strong>Inventory</strong></div>
          <div className="account-controls">
            <div className="account-identity"><strong>{user.username}</strong><span>{user.role}</span></div>
            <button type="button" className="logout-button" onClick={onLogout} title="Sign out"><LogOut size={15} aria-hidden="true" /><span>Sign out</span></button>
          </div>
        </header>

        <main className="content">
          <div className="page-heading">
            <div>
              <div className="eyebrow"><span /> NETWORK OVERVIEW</div>
              <h2>Device inventory</h2>
              <p>Your network, at a glance.</p>
            </div>
            <div className="heading-actions">
              <button className="refresh-button" type="button" onClick={() => setRefresh((current) => current + 1)} disabled={inventory.kind === 'loading'} title="Refresh inventory">
                <RefreshCw size={16} aria-hidden="true" /> <span>Refresh</span>
              </button>
              {user.role === 'admin' && <button className="primary-button" type="button" onClick={() => { setSuccess(''); setShowForm(true) }}><Plus size={16} aria-hidden="true" /> Add Device</button>}
            </div>
          </div>

          {success && <div className="success-message" role="status">{success}</div>}
          {showForm && <DeviceForm api={api} onClose={() => setShowForm(false)} onSuccess={(name) => { setShowForm(false); setSuccess(`${name} added successfully.`); setRefresh((current) => current + 1) }} />}
          {writeError && <div className="summary-error" role="alert">{writeError}</div>}

          <section className="metrics" aria-label="Device summary">
            <article className="metric metric-total">
              <div className="metric-top"><span>Total Devices</span><span className="metric-icon total-icon"><Network size={18} /></span></div>
              <div className="metric-value">{value(devices.length)}</div>
              <div className="metric-foot"><span className="metric-mini-dot" /> Registered devices</div>
            </article>
            <article className="metric">
              <div className="metric-top"><span>Online Devices</span><span className="metric-icon online-icon"><ArrowUpRight size={19} /></span></div>
              <div className="metric-value">{value(onlineCount)}</div>
              <div className="metric-foot"><span className="status-dot online" /> Online</div>
            </article>
            <article className="metric">
              <div className="metric-top"><span>Offline Devices</span><span className="metric-icon offline-icon"><ArrowDownRight size={19} /></span></div>
              <div className="metric-value">{value(offlineCount)}</div>
              <div className="metric-foot"><span className="status-dot offline" /> Offline</div>
            </article>
          </section>
          {inventory.kind === 'error' && hasFilters && <div className="summary-error" role="alert">Could not load inventory totals. <button type="button" onClick={() => setRefresh((current) => current + 1)}>Try again</button></div>}

          <section className="analytics-grid" aria-label="Device and alert analytics">
            <article className="analytics-panel">
              <div className="analytics-panel-heading"><div><div className="section-label">DEVICE HEALTH</div><h3>Devices by type</h3></div><Network size={18} aria-hidden="true" /></div>
              {analytics.kind === 'loading' && <div className="analytics-state" role="status">Loading device analytics...</div>}
              {analytics.kind === 'error' && <div className="analytics-state analytics-error" role="alert">Device analytics unavailable. <button type="button" onClick={() => setRefresh((current) => current + 1)}>Retry</button></div>}
              {analytics.kind === 'ready' && analytics.data.devices_by_type.length === 0 && <div className="analytics-state">No device data yet.</div>}
              {analytics.kind === 'ready' && analytics.data.devices_by_type.length > 0 && <>
                <div className="bar-legend"><span><i className="legend-online" /> Online</span><span><i className="legend-offline" /> Offline</span></div>
                <div className="type-bars">{analytics.data.devices_by_type.map((row) => {
                  const onlineWidth = row.total_count ? `${(row.online_count / row.total_count) * 100}%` : '0%'
                  const offlineWidth = row.total_count ? `${(row.offline_count / row.total_count) * 100}%` : '0%'
                  return <div className="type-bar-row" key={row.device_type}>
                    <div className="type-bar-label"><strong>{row.device_type}</strong><span>{row.total_count}</span></div>
                    <div className="stacked-bar" role="img" aria-label={`${row.device_type}: ${row.online_count} online, ${row.offline_count} offline`}>
                      <span className="bar-online" style={{ width: onlineWidth }} />
                      <span className="bar-offline" style={{ width: offlineWidth }} />
                    </div>
                    <div className="bar-counts"><span>{row.online_count} online</span><span>{row.offline_count} offline</span></div>
                  </div>
                })}</div>
              </>}
            </article>

            <article className="analytics-panel">
              <div className="analytics-panel-heading"><div><div className="section-label">ALERT ACTIVITY</div><h3>Alert analytics</h3></div><CircleAlert size={18} aria-hidden="true" /></div>
              {analytics.kind === 'loading' && <div className="analytics-state" role="status">Loading alert analytics...</div>}
              {analytics.kind === 'error' && <div className="analytics-state analytics-error" role="alert">Alert analytics unavailable. <button type="button" onClick={() => setRefresh((current) => current + 1)}>Retry</button></div>}
              {analytics.kind === 'ready' && <>
                <div className="alert-totals"><div><span>Total alerts</span><strong>{analytics.data.total_alerts}</strong></div><div><span>Repeated-alert devices</span><strong>{analytics.data.repeated_alert_device_count}</strong></div></div>
                <div className="alert-subheading">Repeated alerts</div>
                {analytics.data.repeated_alert_devices.length === 0 ? <div className="analytics-state compact-state">No devices have repeated alerts.</div> : <div className="repeated-alert-list">{analytics.data.repeated_alert_devices.map((device) => <div className="repeated-alert-row" key={device.device_id}><div><strong>{device.device_name}</strong><span>{device.device_id} · {device.device_type}</span></div><b>{device.alert_count}</b></div>)}</div>}
                <div className="alert-subheading latest-heading">Latest alerts</div>
                {analytics.data.latest_alerts.length === 0 ? <div className="analytics-state compact-state">No alerts recorded.</div> : <div className="latest-alert-list">{analytics.data.latest_alerts.slice(0, 4).map((alert) => <div className="latest-alert" key={alert.alert_id}><span className="latest-alert-dot" /><div><strong>{alert.device_name ?? 'Unknown device'} <small>{alert.device_id}</small></strong><p>{alert.message}</p><time dateTime={alert.timestamp}>{new Date(alert.timestamp).toLocaleString()}</time></div></div>)}</div>}
              </>}
            </article>
          </section>

          <section className="inventory" aria-labelledby="inventory-title">
            <div className="inventory-heading">
              <div><div className="section-label">ALL DEVICES</div><h3 id="inventory-title">Inventory <span className="count-badge">{displayedInventory.kind === 'ready' ? displayedDevices.length : '--'}</span></h3></div>
              <div className="updated">{displayedInventory.kind === 'ready' ? `Updated ${displayedInventory.updatedAt.toLocaleTimeString([], { hour: 'numeric', minute: '2-digit' })}` : 'Device list'}</div>
            </div>

            <div className="inventory-controls">
              <label className="search-control"><span className="visually-hidden">Search devices</span><Search size={16} aria-hidden="true" /><input type="search" value={search} onChange={(event) => setSearch(event.target.value)} placeholder="Search devices" /></label>
              <label className="filter-control"><span>Status</span><select value={status} onChange={(event) => setStatus(event.target.value as DeviceStatus | '')}><option value="">All statuses</option><option value="online">Online</option><option value="offline">Offline</option></select></label>
              <label className="filter-control"><span>Device type</span><select value={deviceType} onChange={(event) => setDeviceType(event.target.value as DeviceType | '')}><option value="">All types</option><option value="router">Router</option><option value="switch">Switch</option><option value="server">Server</option></select></label>
              <button type="button" className="clear-filters" disabled={!hasFilters} onClick={() => { setSearch(''); setStatus(''); setDeviceType('') }}>Clear filters</button>
            </div>

            {displayedInventory.kind === 'loading' && <div className="state-message" role="status">Loading devices...</div>}
            {displayedInventory.kind === 'error' && <div className="state-message error-state" role="alert"><CircleAlert size={20} /><div><strong>Could not load devices</strong><p>Check that the API is running, then try again.</p></div><button type="button" onClick={() => setRefresh((current) => current + 1)}>Try again</button></div>}
            {displayedInventory.kind === 'ready' && displayedDevices.length === 0 && <div className="state-message" role="status">{hasFilters ? 'No devices match your filters.' : 'No devices registered yet.'}</div>}
            {displayedInventory.kind === 'ready' && displayedDevices.length > 0 && (
              <div className="table-scroll">
                <table>
                  <thead><tr><th scope="col">Device</th><th scope="col">Device ID</th><th scope="col">Type</th><th scope="col">IP address</th><th scope="col">Status</th>{user.role === 'admin' && <th scope="col">Actions</th>}</tr></thead>
                  <tbody>{displayedDevices.map((device) => (
                    <tr key={device.device_id}>
                      <td><div className="device-name"><span className="device-icon">{device.device_type === 'server' ? <Server size={17} /> : <Router size={17} />}</span><strong>{device.name}</strong></div></td>
                      <td className="device-id">{device.device_id}</td>
                      <td><span className="type-label">{device.device_type}</span></td>
                      <td className="ip-address">{device.ip_address}</td>
                      <td><span className={`status-pill ${device.status}`}><span className={`status-dot ${device.status}`} />{device.status === 'online' ? 'Online' : 'Offline'}</span></td>
                      {user.role === 'admin' && <td><div className="status-actions"><label className="visually-hidden" htmlFor={`status-${device.device_id}`}>Set status for {device.name}</label><select id={`status-${device.device_id}`} value={statusDrafts[device.device_id] ?? device.status} onChange={(event) => setStatusDrafts((drafts) => ({ ...drafts, [device.device_id]: event.target.value as DeviceStatus }))}><option value="online">Online</option><option value="offline">Offline</option></select><button type="button" className="save-status-button" disabled={(statusDrafts[device.device_id] ?? device.status) === device.status || updatingIds.includes(device.device_id)} onClick={() => void saveDeviceStatus(device)}>{updatingIds.includes(device.device_id) ? 'Saving…' : 'Save'}</button></div></td>}
                    </tr>
                  ))}</tbody>
                </table>
              </div>
            )}
            {displayedInventory.kind === 'ready' && <div className="table-footer"><span>Showing {displayedDevices.length} {displayedDevices.length === 1 ? 'device' : 'devices'}</span><span>NetPulse inventory</span></div>}
          </section>
          <footer className="page-footer"><span>NETPULSE / NETWORK OPERATIONS</span><span>DEVICE INVENTORY</span></footer>
        </main>
      </div>
    </div>
  )
}

export default Dashboard