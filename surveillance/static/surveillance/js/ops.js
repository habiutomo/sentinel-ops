(() => {
  'use strict';

  const cfg = window.OPS_CONFIG || {};
  // Default: Indonesia (centered to show whole archipelago)
  const DEFAULT_CENTER = [-2.6000, 118.0000];
  const DEFAULT_ZOOM = 5;
  const cameras = JSON.parse(document.getElementById('ops-cameras-data')?.textContent || '[]');
  let events = [];
  try { events = JSON.parse(document.getElementById('ops-events-seed')?.textContent || '[]'); } catch (_) { events = []; }

  const state = {
    filter: 'all',
    query: '',
    selectedId: null,
    view: 'map',
    grid: 3,
    mapMode: 'dark',
    cameras: cameras.map(normalizeCamera),
    events: Array.isArray(events) ? events.slice() : [],
  };

  const els = {
    clock: document.getElementById('ops-clock'),
    leftFootTime: document.getElementById('left-foot-time'),
    deviceList: document.getElementById('device-list'),
    visibleCount: document.getElementById('visible-count'),
    deviceCountLabel: document.getElementById('device-count-label'),
    search: document.getElementById('device-search'),
    filterRow: document.getElementById('type-filters'),
    tabMap: document.getElementById('tab-map'),
    tabFeed: document.getElementById('tab-feed'),
    viewMap: document.getElementById('view-map'),
    viewFeed: document.getElementById('view-feed'),
    feedGrid: document.getElementById('feed-grid'),
    feedSub: document.getElementById('feed-sub'),
    statActive: document.getElementById('stat-active'),
    statOffline: document.getElementById('stat-offline'),
    statAlerts: document.getElementById('stat-alerts'),
    alertCount: document.getElementById('alert-count'),
    alertList: document.getElementById('alert-list'),
    activeStreamList: document.getElementById('active-stream-list'),
    batteryValue: document.getElementById('battery-value'),
    batteryBar: document.getElementById('battery-bar-fill'),
    batteryRing: document.getElementById('battery-ring'),
    banner: document.getElementById('alert-banner'),
    bannerTitle: document.getElementById('alert-banner-title'),
    bannerMsg: document.getElementById('alert-banner-msg'),
    bannerIcon: document.getElementById('alert-banner-icon'),
    bannerClose: document.getElementById('alert-banner-close'),
    mdc: document.getElementById('map-detail-card'),
    mdcType: document.getElementById('mdc-type'),
    mdcName: document.getElementById('mdc-name'),
    mdcStatus: document.getElementById('mdc-status'),
    mdcZone: document.getElementById('mdc-zone'),
    mdcPower: document.getElementById('mdc-power'),
    mdcCoord: document.getElementById('mdc-coord'),
    mdcViewFeed: document.getElementById('mdc-view-feed'),
    mdcOpenDetail: document.getElementById('mdc-open-detail'),
    mdcClose: document.getElementById('mdc-close'),
    activeFeedCount: document.getElementById('active-feed-count'),
    mapModeLabel: document.getElementById('map-mode-label'),
  };

  const TYPE_COLORS = { cctv: '#3b82f6', bodycam: '#f59e0b', drone: '#10b981', alarm: '#ef4444' };
  const TYPE_LABELS = { cctv: 'CCTV', bodycam: 'BODYCAM', drone: 'DRONE', alarm: 'ALARM' };
  // DEFAULT_CENTER moved above to avoid TDZ during state init

  function normalizeCamera(c) {
    const n = Object.assign({}, c);
    n.device_type = (n.device_type || 'cctv').toLowerCase();
    n.status = (n.status || 'offline').toLowerCase();
    n.zone = n.zone || inferZone(n);
    n.battery_percent = n.battery_percent == null ? defaultBattery(n) : Number(n.battery_percent);
    n.signal_percent = n.signal_percent == null ? defaultSignal(n) : Number(n.signal_percent);
    const coords = ensureCoords(n);
    n.latitude = coords[0];
    n.longitude = coords[1];
    return n;
  }

  function inferZone(c) {
    if (c.device_type === 'drone') return 'Aerial';
    if (c.device_type === 'bodycam') return 'Mobile';
    const name = ((c.name || '') + ' ' + (c.location || '')).toLowerCase();
    if (name.includes('gate') || name.includes('park') || name.includes('perimeter')) return 'Perimeter';
    return 'Interior';
  }
  function defaultBattery(c) {
    if (c.device_type === 'drone') return 72;
    if (c.device_type === 'bodycam') return 68;
    return 100;
  }
  function defaultSignal(c) {
    if (c.status === 'offline') return 0;
    if (c.status === 'maintenance') return 50;
    return 90;
  }
  function ensureCoords(c) {
    if (typeof c.latitude === 'number' && typeof c.longitude === 'number') return [c.latitude, c.longitude];
    // Fallback: spread devices around Indonesia so nothing lands at (0,0)
    const hash = hashStr(String(c.code || c.id || c.name || Math.random()));
    const lat = -2.5 + ((hash % 120) - 60) / 12;      // approx -7.5 .. +2.5
    const lng = 118.0 + (((Math.floor(hash / 120)) % 160) - 80) / 5; // approx 102 .. 134
    return [lat, lng];
  }
  function hashStr(s) { let h = 0; for (let i=0;i<s.length;i++){h=((h<<5)-h)+s.charCodeAt(i);h|=0;} return Math.abs(h); }

  function fmtClock(d) {
    const pad = (n) => String(n).padStart(2,'0');
    return `${pad(d.getDate())}-${pad(d.getMonth()+1)}-${d.getFullYear()} ${pad(d.getHours())}:${pad(d.getMinutes())}:${pad(d.getSeconds())}`;
  }
  function fmtTime(d) {
    const pad = (n) => String(n).padStart(2,'0');
    return `${pad(d.getHours())}:${pad(d.getMinutes())}:${pad(d.getSeconds())}`;
  }

  function tickClock() {
    const s = fmtClock(new Date());
    if (els.clock) els.clock.textContent = s;
    if (els.leftFootTime) els.leftFootTime.textContent = s.slice(11);
  }

  function getFiltered() {
    const q = state.query.trim().toLowerCase();
    return state.cameras.filter(c => {
      if (state.filter !== 'all' && c.device_type !== state.filter) return false;
      if (!q) return true;
      const hay = `${c.name} ${c.code} ${c.location} ${c.zone} ${c.device_type}`.toLowerCase();
      return hay.includes(q);
    });
  }

  function statusClass(status) {
    const s = (status||'').toLowerCase();
    if (s === 'online') return 'status-online';
    if (s === 'offline') return 'status-offline';
    if (s === 'standby') return 'status-standby';
    if (s === 'patrol') return 'status-patrol';
    if (s === 'maintenance') return 'status-maintenance';
    return 'status-offline';
  }
  function statusLabel(status) {
    const s = (status||'').toLowerCase();
    return s ? s.charAt(0).toUpperCase() + s.slice(1) : 'Unknown';
  }

  function iconSvg(type) {
    const icons = {
      cctv: '<svg viewBox="0 0 24 24" width="17" height="17" fill="none" stroke="currentColor" stroke-width="1.8"><path d="M3 7h11v8H3z"/><path d="M14 9l7-3v10l-7-3"/><circle cx="8" cy="11" r="2"/></svg>',
      bodycam: '<svg viewBox="0 0 24 24" width="17" height="17" fill="none" stroke="currentColor" stroke-width="1.8"><rect x="5" y="3" width="10" height="14" rx="2"/><circle cx="10" cy="9" r="2"/><path d="M15 8l4-2v8l-4-2"/></svg>',
      drone: '<svg viewBox="0 0 24 24" width="17" height="17" fill="none" stroke="currentColor" stroke-width="1.8"><circle cx="12" cy="12" r="2.5"/><path d="M7 7l3 3M17 7l-3 3M7 17l3-3M17 17l-3-3"/><path d="M4 5h3M17 5h3M4 19h3M17 19h3"/></svg>',
      alarm: '<svg viewBox="0 0 24 24" width="17" height="17" fill="none" stroke="currentColor" stroke-width="1.8"><path d="M12 3l9 16H3l9-16z"/><path d="M12 9v3"/><circle cx="12" cy="15" r=".8" fill="currentColor" stroke="none"/></svg>',
    };
    return icons[type] || icons.cctv;
  }

  function renderDeviceList() {
    const items = getFiltered();
    els.visibleCount.textContent = String(items.length);
    els.deviceCountLabel.textContent = `${state.cameras.length} devices registered`;
    if (!items.length) {
      els.deviceList.innerHTML = '<div class="alert-empty">No devices match filter.</div>';
      return;
    }
    els.deviceList.innerHTML = items.map(c => {
      const selected = c.id === state.selectedId ? 'selected' : '';
      const level = c.device_type === 'cctv' || c.device_type === 'alarm' ? (c.signal_percent ?? 0) : (c.battery_percent ?? 0);
      const barClass = level < 25 ? 'low' : (level < 55 ? 'mid' : '');
      const barLabel = c.device_type === 'cctv' || c.device_type === 'alarm' ? `SIG ${level}%` : `BAT ${level}%`;
      return `
        <div class="device-item ${selected}" data-id="${c.id}">
          <div class="device-icon ${c.device_type}">${iconSvg(c.device_type)}</div>
          <div class="device-main">
            <div class="device-name">${escapeHtml(c.name)}</div>
            <div class="device-meta">${escapeHtml(c.code)} • ${escapeHtml(c.location || '-')}</div>
          </div>
          <div class="device-right">
            <span class="status-badge ${statusClass(c.status)}">${escapeHtml(statusLabel(c.status).toUpperCase())}</span>
            <div class="mini-bar" title="${barLabel}"><div class="mini-bar-fill ${barClass}" style="width:${Math.max(0,Math.min(100,level))}%"></div></div>
          </div>
        </div>`;
    }).join('');

    els.deviceList.querySelectorAll('.device-item').forEach(item => {
      item.addEventListener('click', () => {
        const id = Number(item.dataset.id);
        selectDevice(id, { pan: true, openCard: true });
      });
    });
  }

  function escapeHtml(s) {
    return String(s ?? '').replace(/[&<>"']/g, m => ({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[m]));
  }

  // Map (local/offline rendering - no API key required)
  let map = null;
  let darkLayer = null;
  let satLayer = null;
  let markers = {};
  let markerLayer = null;

  const LocalGrid = L.GridLayer.extend({
    initialize: function(variant, options) {
      this.variant = variant || 'dark';
      L.GridLayer.prototype.initialize.call(this, options);
    },
    createTile: function(coords) {
      const size = this.getTileSize();
      const canvas = document.createElement('canvas');
      canvas.width = size.x; canvas.height = size.y;
      const ctx = canvas.getContext('2d');
      const sat = this.variant === 'sat';
      ctx.fillStyle = sat ? '#16231a' : '#0a1017';
      ctx.fillRect(0, 0, size.x, size.y);

      const minor = sat ? 'rgba(120,170,130,0.10)' : 'rgba(60,95,140,0.13)';
      const major = sat ? 'rgba(150,210,160,0.18)' : 'rgba(90,145,210,0.20)';
      const step = 64;
      ctx.strokeStyle = minor; ctx.lineWidth = 1;
      for (let x = 0; x <= size.x; x += step) { ctx.beginPath(); ctx.moveTo(x + 0.5, 0); ctx.lineTo(x + 0.5, size.y); ctx.stroke(); }
      for (let y = 0; y <= size.y; y += step) { ctx.beginPath(); ctx.moveTo(0, y + 0.5); ctx.lineTo(size.x, y + 0.5); ctx.stroke(); }
      ctx.strokeStyle = major;
      for (let x = 0; x <= size.x; x += 256) { ctx.beginPath(); ctx.moveTo(x + 0.5, 0); ctx.lineTo(x + 0.5, size.y); ctx.stroke(); }
      for (let y = 0; y <= size.y; y += 256) { ctx.beginPath(); ctx.moveTo(0, y + 0.5); ctx.lineTo(size.x, y + 0.5); ctx.stroke(); }

      // tactical terrain hints (deterministic)
      const seed = (coords.x * 73856093) ^ (coords.y * 19349663) ^ (coords.z * 83492791);
      function rnd(n) { const x = Math.sin(seed + n) * 10000; return x - Math.floor(x); }
      ctx.strokeStyle = sat ? 'rgba(110,170,110,0.10)' : 'rgba(70,120,170,0.09)';
      ctx.lineWidth = 1;
      for (let i = 0; i < 3; i++) {
        ctx.beginPath();
        const sx = rnd(i*10) * size.x, sy = rnd(i*10+1) * size.y;
        ctx.moveTo(sx, sy);
        for (let k = 1; k < 5; k++) ctx.lineTo(rnd(i*10+k*2)*size.x, rnd(i*10+k*2+1)*size.y);
        ctx.stroke();
      }
      ctx.fillStyle = sat ? 'rgba(120,190,120,0.07)' : 'rgba(80,140,210,0.06)';
      for (let i = 0; i < 40; i++) { ctx.fillRect((rnd(i+100)*size.x)|0, (rnd(i+200)*size.y)|0, 2, 2); }

      // sector label
      ctx.fillStyle = sat ? 'rgba(170,220,170,0.22)' : 'rgba(120,170,220,0.20)';
      ctx.font = '10px JetBrains Mono, monospace';
      ctx.fillText(`SEC ${coords.z}.${Math.abs(coords.x)%100}.${Math.abs(coords.y)%100}`, 8, 16);

      ctx.strokeStyle = sat ? 'rgba(120,170,130,0.10)' : 'rgba(60,100,150,0.10)';
      ctx.strokeRect(0.5, 0.5, size.x - 1, size.y - 1);
      return canvas;
    }
  });

  function initMap() {
    const indonesiaBounds = L.latLngBounds([[-11.0, 95.0], [6.5, 141.0]]);
    map = L.map('ops-map', {
      zoomControl: true,
      preferCanvas: true,
      attributionControl: true,
      minZoom: 4,
      maxBounds: indonesiaBounds.pad(0.18),
      maxBoundsViscosity: 0.8,
    });

    // Peta nyata (tanpa API key)
    darkLayer = L.tileLayer('https://server.arcgisonline.com/ArcGIS/rest/services/World_Street_Map/MapServer/tile/{z}/{y}/{x}', {
      maxZoom: 19,
      minZoom: 3,
      attribution: 'Tiles &copy; Esri &mdash; Sources: Esri, TomTom, Garmin, FAO, NOAA, USGS, OpenStreetMap contributors',
    });
    satLayer = L.tileLayer('https://server.arcgisonline.com/ArcGIS/rest/services/World_Imagery/MapServer/tile/{z}/{y}/{x}', {
      maxZoom: 19,
      minZoom: 3,
      attribution: 'Tiles &copy; Esri',
    });

    darkLayer.addTo(map);
    markerLayer = L.layerGroup().addTo(map);
    renderMarkers();
    // Default view: seluruh wilayah Indonesia
    map.fitBounds(indonesiaBounds, { animate: false });
  }

  function markerIcon(camera, selected) {
    const type = camera.device_type || 'cctv';
    const offline = camera.status === 'offline' ? 'offline' : '';
    const sel = selected ? 'selected' : '';
    return L.divIcon({
      className: 'sentinel-marker',
      html: `<div class="marker-pin ${type} ${offline} ${sel}"><div class="marker-pin-inner"></div></div>`,
      iconSize: [30, 30],
      iconAnchor: [8, 30],
      popupAnchor: [8, -28],
    });
  }

  function renderMarkers() {
    markerLayer.clearLayers();
    markers = {};
    state.cameras.forEach(c => {
      if (typeof c.latitude !== 'number' || typeof c.longitude !== 'number') return;
      const marker = L.marker([c.latitude, c.longitude], { icon: markerIcon(c, c.id === state.selectedId) });
      marker.on('click', () => selectDevice(c.id, { pan: false, openCard: true }));
      marker.addTo(markerLayer);
      markers[c.id] = marker;
    });
  }

  function updateMarkerSelection() {
    state.cameras.forEach(c => {
      const m = markers[c.id];
      if (m) m.setIcon(markerIcon(c, c.id === state.selectedId));
    });
  }

  function fitIndonesia(animate) {
    if (!map) return;
    map.fitBounds([[-11.0, 95.0], [6.5, 141.0]], { animate: !!animate, padding: [20, 20] });
  }

  function fitMapToDevices(animate) {
    if (!map) return;
    const pts = state.cameras
      .filter(c => typeof c.latitude === 'number' && typeof c.longitude === 'number')
      .map(c => [c.latitude, c.longitude]);
    if (!pts.length) { fitIndonesia(animate); return; }
    if (pts.length === 1) { map.setView(pts[0], 13, { animate: !!animate }); return; }
    const bounds = L.latLngBounds(pts);
    map.fitBounds(bounds.pad(0.22), { animate: !!animate, maxZoom: 13 });
  }

  function selectDevice(id, opts = {}) {
    state.selectedId = id;
    const cam = state.cameras.find(c => c.id === id);
    renderDeviceList();
    updateMarkerSelection();
    if (cam && opts.pan && map) {
      const targetZoom = Math.max(map.getZoom(), 13);
      map.flyTo([cam.latitude, cam.longitude], targetZoom, { animate: true, duration: 0.8 });
    }
    if (cam && opts.openCard) showDetailCard(cam);
    if (opts.switchFeed) showFeedForCamera(id);
    syncActiveStreamHighlight();
  }

  function showDetailCard(cam) {
    els.mdc.hidden = false;
    els.mdcType.textContent = TYPE_LABELS[cam.device_type] || 'DEVICE';
    els.mdcName.textContent = cam.name || '-';
    els.mdcStatus.textContent = statusLabel(cam.status);
    els.mdcStatus.style.color = statusColor(cam.status);
    els.mdcZone.textContent = cam.zone || '-';
    const power = (cam.device_type === 'cctv' || cam.device_type === 'alarm')
      ? `Signal ${cam.signal_percent ?? '-'}%`
      : `Battery ${cam.battery_percent ?? '-'}% / Sig ${cam.signal_percent ?? '-'}%`;
    els.mdcPower.textContent = power;
    els.mdcCoord.textContent = `${Number(cam.latitude).toFixed(5)}, ${Number(cam.longitude).toFixed(5)}`;
    els.mdcOpenDetail.href = cam.detail_url || '#';
    els.mdcViewFeed.onclick = () => showFeedForCamera(cam.id);
  }
  function statusColor(status) {
    const s = (status||'').toLowerCase();
    if (s === 'online' || s === 'patrol') return '#34d399';
    if (s === 'offline') return '#f87171';
    if (s === 'standby' || s === 'maintenance') return '#fbbf24';
    return '#dbe7f5';
  }

  function hideDetailCard() {
    els.mdc.hidden = true;
    state.selectedId = null;
    renderDeviceList();
    updateMarkerSelection();
    syncActiveStreamHighlight();
  }

  // Views
  function setView(view) {
    state.view = view;
    const mapOn = view === 'map';
    els.viewMap.style.display = mapOn ? '' : 'none';
    els.viewFeed.style.display = mapOn ? 'none' : 'flex';
    els.tabMap.classList.toggle('active', mapOn);
    els.tabFeed.classList.toggle('active', !mapOn);
    if (mapOn && map) {
      setTimeout(() => map.invalidateSize(), 60);
    } else {
      renderFeedGrid();
    }
  }

  function showFeedForCamera(id) {
    state.selectedId = id;
    setView('feed');
    renderDeviceList();
    updateMarkerSelection();
    const cam = state.cameras.find(c => c.id === id);
    if (cam) showDetailCard(cam);
    setTimeout(() => {
      const card = els.feedGrid.querySelector(`[data-feed-id="${id}"]`);
      if (card) card.scrollIntoView({ block: 'nearest', behavior: 'smooth' });
      syncActiveStreamHighlight();
    }, 80);
  }

  function feedMediaUrl(cam) {
    // Local/demo streams only - no external API key required
    if (cam.is_demo) {
      const code = encodeURIComponent((cam.code || 'cam').toLowerCase());
      return `/demo/${code}/mjpeg/`;
    }
    if ((cam.stream_type === 'mjpeg' || cam.stream_type === 'snapshot') && cam.stream_url) {
      return cam.stream_url;
    }
    // Fallback to local snapshot endpoint (proxied by server, no API key)
    return cam.snapshot_url || '';
  }

  function renderFeedGrid() {
    const cams = state.cameras.filter(c => c.device_type !== 'alarm');
    const selected = state.selectedId;
    const ordered = cams.slice().sort((a,b) => (a.id === selected ? -1 : b.id === selected ? 1 : 0));
    els.feedSub.textContent = `Showing ${ordered.length} camera feeds`;
    els.feedGrid.className = `feed-grid grid-${state.grid}`;
    els.feedGrid.innerHTML = ordered.map(c => {
      const isOffline = c.status === 'offline';
      const src = feedMediaUrl(c);
      const media = (!src || isOffline)
        ? `<div class="feed-offline"><strong>NO SIGNAL</strong><span>${escapeHtml(c.code || '')}</span></div>`
        : `<img src="${escapeHtml(src)}" alt="${escapeHtml(c.name)}" loading="lazy" data-stream-src="${escapeHtml(src)}" onerror="this.style.display='none';this.parentElement.insertAdjacentHTML('beforeend','<div class=\\'feed-offline\\'><strong>NO SIGNAL</strong><span>${escapeHtml(c.code||'')}</span></div>')">`;
      const rec = (!isOffline && (c.status === 'online' || c.status === 'patrol')) ? `<span class="feed-rec"><span class="feed-rec-dot"></span>REC</span>` : `<span class="feed-rec" style="color:#94a3b8"><span class="feed-rec-dot" style="background:#64748b;box-shadow:none;animation:none"></span>${escapeHtml(statusLabel(c.status).toUpperCase())}</span>`;
      return `
        <div class="feed-card" data-feed-id="${c.id}" style="${c.id===selected?'outline:2px solid #06b6d4;outline-offset:-2px':''}">
          ${media}
          <div class="feed-noise"></div>
          <div class="feed-overlay"></div>
          <div class="feed-top">
            <div>
              <div class="feed-cam-name">${escapeHtml(c.name)}</div>
              <div class="feed-cam-loc">${escapeHtml(c.location || c.code || '')}</div>
            </div>
            ${rec}
          </div>
          <div class="feed-bottom">
            <span class="feed-status ${statusClass(c.status)}">${escapeHtml(statusLabel(c.status).toUpperCase())}</span>
            <span class="feed-time" data-feed-clock="${c.id}">${fmtTime(new Date())}</span>
          </div>
        </div>`;
    }).join('');

    els.feedGrid.querySelectorAll('.feed-card').forEach(card => {
      card.addEventListener('click', () => {
        const id = Number(card.dataset.feedId);
        state.selectedId = id;
        const cam = state.cameras.find(x => x.id === id);
        if (cam) showDetailCard(cam);
        renderDeviceList();
        updateMarkerSelection();
        renderFeedGrid();
        syncActiveStreamHighlight();
      });
    });
  }

  function updateFeedClocks() {
    const t = fmtTime(new Date());
    els.feedGrid?.querySelectorAll('[data-feed-clock]').forEach(n => n.textContent = t);
  }
  function refreshFeedSnapshots() {
    if (state.view !== 'feed') return;
    els.feedGrid?.querySelectorAll('.feed-card img').forEach(img => {
      const src = img.getAttribute('src') || '';
      if (!src) return;
      const base = src.split('?')[0];
      // Refresh snapshots (non-mjpeg) to keep them alive
      if (base.includes('/snapshot')) img.src = base + '?t=' + Date.now();
    });
  }
  function refreshMjpegOnly() {
    // MJPEG streams don't need refresh; snapshots do.
    if (state.view !== 'feed') return;
    els.feedGrid?.querySelectorAll('.feed-card img').forEach(img => {
      const src = img.getAttribute('src') || '';
      if (src.includes('/snapshot')) {
        const base = src.split('?')[0];
        img.src = base + '?t=' + Date.now();
      }
    });
  }

  // Right panel
  function computeStats() {
    const active = state.cameras.filter(c => ['online','patrol'].includes(c.status)).length;
    const offline = state.cameras.filter(c => c.status === 'offline').length;
    const batteries = state.cameras.filter(c => c.battery_percent != null && ['bodycam','drone'].includes(c.device_type)).map(c => c.battery_percent);
    const avgBattery = batteries.length ? Math.round(batteries.reduce((a,b)=>a+b,0)/batteries.length) : 72;
    const totalAlerts = state.events.length;
    return { active, offline, avgBattery, totalAlerts };
  }

  function renderStats() {
    const s = computeStats();
    els.statActive.textContent = String(s.active);
    els.statOffline.textContent = String(s.offline);
    els.statAlerts.textContent = String(s.totalAlerts);
    els.activeFeedCount.textContent = String(s.active);
    els.alertCount.textContent = String(s.totalAlerts);
    els.batteryValue.textContent = s.avgBattery + '%';
    els.batteryBar.style.width = s.avgBattery + '%';
    const circumference = 188.5;
    const offset = circumference - (Math.max(0, Math.min(100, s.avgBattery)) / 100) * circumference;
    els.batteryRing.style.strokeDashoffset = String(offset);
  }

  function renderAlerts() {
    const items = state.events.slice(0, 10);
    if (!items.length) {
      els.alertList.innerHTML = '<div class="alert-empty">No active alerts.</div>';
      return;
    }
    els.alertList.innerHTML = items.map(ev => `
      <div class="alert-item sev-${escapeHtml(ev.severity || 'medium')}" data-event-id="${ev.id || ''}">
        <span class="alert-sev-dot"></span>
        <div class="alert-body">
          <div class="alert-msg">${escapeHtml(ev.message || '')}</div>
          <div class="alert-meta">
            <span class="alert-sev-label">${escapeHtml((ev.severity_label || ev.severity || 'alert').toUpperCase())}</span>
            <span class="alert-time">${escapeHtml(ev.occurred_at || '')}</span>
          </div>
        </div>
      </div>`).join('');
  }

  function showBanner(ev) {
    const sev = (ev.severity || '').toLowerCase();
    const critical = sev === 'critical' || sev === 'high';
    els.banner.style.display = 'flex';
    els.banner.classList.toggle('critical', critical);
    els.bannerTitle.textContent = critical ? 'CRITICAL ALERT' : 'WARNING';
    els.bannerMsg.textContent = ev.message || 'New alert received';
    els.bannerIcon.textContent = '!';
    clearTimeout(showBanner._t);
    showBanner._t = setTimeout(() => { els.banner.style.display = 'none'; }, 7000);
  }

  function pushEvent(ev) {
    ev.id = ev.id || Date.now() + Math.random();
    ev.occurred_at = ev.occurred_at || fmtTime(new Date());
    state.events.unshift(ev);
    if (state.events.length > 30) state.events.length = 30;
    renderAlerts();
    renderStats();
    showBanner(ev);
  }

  function renderZones() {
    const counts = { Perimeter:0, Interior:0, Mobile:0, Aerial:0 };
    state.cameras.forEach(c => { const z = c.zone || inferZone(c); if (counts[z] == null) counts[z]=0; counts[z]++; });
    const max = Math.max(1, ...Object.values(counts));
    for (const [name, count] of Object.entries(counts)) {
      const id = name.toLowerCase();
      const val = document.getElementById('zone-' + id);
      const bar = document.getElementById('zone-bar-' + id);
      if (val) val.textContent = String(count);
      if (bar) bar.style.width = ((count / max) * 100) + '%';
    }
  }

  function renderActiveStreams() {
    const items = state.cameras.filter(c => c.device_type !== 'alarm' && ['online','patrol','standby'].includes(c.status)).slice(0, 6);
    els.activeStreamList.innerHTML = items.map(c => `
      <div class="stream-item" data-stream-id="${c.id}">
        <span class="stream-dot" style="${c.status==='standby'?'background:#f59e0b;box-shadow:0 0 10px rgba(245,158,11,.9)':''}"></span>
        <span class="stream-name">${escapeHtml(c.name)}</span>
        <span class="stream-meta">${escapeHtml(c.code || '')}</span>
      </div>`).join('') || '<div class="alert-empty">No active streams.</div>';

    els.activeStreamList.querySelectorAll('.stream-item').forEach(el => {
      el.addEventListener('click', () => selectDevice(Number(el.dataset.streamId), { pan: true, openCard: true }));
    });
  }

  function syncActiveStreamHighlight() {
    els.activeStreamList?.querySelectorAll('.stream-item').forEach(el => {
      el.style.background = Number(el.dataset.streamId) === state.selectedId ? '#121a24' : '';
    });
  }

  // Simulation
  const simMessages = [
    { severity:'medium', severity_label:'MEDIUM', message:'Motion detected - Gate B', type:'motion' },
    { severity:'low', severity_label:'LOW', message:'Drone returning to base - Drone Alpha', type:'other' },
    { severity:'critical', severity_label:'CRITICAL', message:'Intruder detected - Warehouse Bay 2', type:'intrusion' },
    { severity:'high', severity_label:'HIGH', message:'Storage 85% full - Server', type:'other' },
    { severity:'high', severity_label:'HIGH', message:'Signal lost - Officer Dani', type:'offline' },
    { severity:'medium', severity_label:'MEDIUM', message:'Perimeter breach attempt - Parking Lot East', type:'motion' },
    { severity:'low', severity_label:'LOW', message:'Drone Alpha battery below 60%', type:'other' },
    { severity:'medium', severity_label:'MEDIUM', message:'Unauthorized badge scan - Lobby Reception', type:'intrusion' },
  ];

  function simulateTick() {
    // Move drones/bodycams slightly
    state.cameras.forEach(c => {
      if (c.device_type === 'drone' && c.status !== 'offline' && c.status !== 'maintenance') {
        c.latitude += (Math.random() - 0.5) * 0.00035;
        c.longitude += (Math.random() - 0.5) * 0.00045;
        c.battery_percent = Math.max(15, (c.battery_percent ?? 70) - (Math.random() * 0.4));
        const m = markers[c.id];
        if (m) m.setLatLng([c.latitude, c.longitude]);
      }
      if (c.device_type === 'bodycam' && (c.status === 'online' || c.status === 'patrol')) {
        c.latitude += (Math.random() - 0.5) * 0.00015;
        c.longitude += (Math.random() - 0.5) * 0.00018;
        c.battery_percent = Math.max(10, (c.battery_percent ?? 70) - (Math.random() * 0.2));
        const m = markers[c.id];
        if (m) m.setLatLng([c.latitude, c.longitude]);
      }
      // random signal fluctuation
      if (c.status !== 'offline') {
        const delta = Math.round((Math.random() - 0.5) * 4);
        c.signal_percent = Math.max(20, Math.min(100, (c.signal_percent ?? 90) + delta));
      }
    });

    // Update selected detail card values
    if (state.selectedId) {
      const cam = state.cameras.find(c => c.id === state.selectedId);
      if (cam && !els.mdc.hidden) showDetailCard(cam);
    }
    renderDeviceList();
    renderZones();
    renderStats();
    renderActiveStreams();
  }

  function simulateAlert() {
    const pick = simMessages[Math.floor(Math.random() * simMessages.length)];
    const cam = state.cameras[Math.floor(Math.random() * state.cameras.length)];
    const msg = pick.message;
    pushEvent({
      message: msg,
      severity: pick.severity,
      severity_label: pick.severity_label,
      type: pick.type,
      occurred_at: fmtTime(new Date()),
      camera: cam ? cam.name : 'System',
      camera_id: cam ? cam.id : null,
    });
  }

  // Poll server state
  async function pollState() {
    if (!cfg.stateUrl) return;
    try {
      const res = await fetch(cfg.stateUrl, { headers: { 'Accept': 'application/json' } });
      if (!res.ok) return;
      const data = await res.json();
      if (Array.isArray(data.cameras)) {
        data.cameras.forEach(incoming => {
          const local = state.cameras.find(c => c.id === incoming.id);
          if (local) {
            local.status = incoming.status || local.status;
            local.status_label = incoming.status_label || local.status_label;
            local.name = incoming.name || local.name;
            local.location = incoming.location || local.location;
            local.battery_percent = incoming.battery_percent ?? local.battery_percent;
            local.signal_percent = incoming.signal_percent ?? local.signal_percent;
            // keep simulated movement for drones/bodycams but accept server coords if provided and no simulation drift wanted
            if (local.device_type !== 'drone' && local.device_type !== 'bodycam') {
              if (typeof incoming.latitude === 'number') local.latitude = incoming.latitude;
              if (typeof incoming.longitude === 'number') local.longitude = incoming.longitude;
            }
          } else {
            state.cameras.push(normalizeCamera(incoming));
          }
        });
      }
      if (Array.isArray(data.events) && data.events.length) {
        // merge by id/message+time simple dedupe
        const seen = new Set(state.events.map(e => String(e.id || e.message + e.occurred_at)));
        data.events.forEach(ev => {
          const key = String(ev.id || ev.message + ev.occurred_at);
          if (!seen.has(key)) {
            state.events.unshift(ev);
            seen.add(key);
          }
        });
        state.events.sort((a,b)=> (b.id||0) - (a.id||0));
        if (state.events.length > 30) state.events.length = 30;
      }
      renderDeviceList();
      renderMarkers();
      renderAlerts();
      renderStats();
      renderZones();
      renderActiveStreams();
      if (state.view === 'feed') renderFeedGrid();
    } catch (_) { /* ignore */ }
  }

  function wireEvents() {
    els.search.addEventListener('input', (e) => { state.query = e.target.value; renderDeviceList(); });

    els.filterRow.querySelectorAll('.filter-chip').forEach(btn => {
      btn.addEventListener('click', () => {
        els.filterRow.querySelectorAll('.filter-chip').forEach(b => b.classList.remove('active'));
        btn.classList.add('active');
        state.filter = btn.dataset.filter || 'all';
        renderDeviceList();
      });
    });

    els.tabMap.addEventListener('click', () => setView('map'));
    els.tabFeed.addEventListener('click', () => setView('feed'));

    document.getElementById('btn-dark-map').addEventListener('click', () => {
      if (map.hasLayer(satLayer)) map.removeLayer(satLayer);
      if (!map.hasLayer(darkLayer)) darkLayer.addTo(map);
      document.getElementById('btn-dark-map').classList.add('active');
      document.getElementById('btn-sat-map').classList.remove('active');
      els.mapModeLabel.textContent = 'PETA JALAN';
    });
    document.getElementById('btn-sat-map').addEventListener('click', () => {
      if (map.hasLayer(darkLayer)) map.removeLayer(darkLayer);
      if (!map.hasLayer(satLayer)) satLayer.addTo(map);
      document.getElementById('btn-sat-map').classList.add('active');
      document.getElementById('btn-dark-map').classList.remove('active');
      els.mapModeLabel.textContent = 'SATELIT';
    });
    const fitBtn = document.getElementById('btn-fit-map');
    if (fitBtn) fitBtn.addEventListener('click', () => fitIndonesia(true));

    els.mdcClose.addEventListener('click', hideDetailCard);
    els.bannerClose.addEventListener('click', () => { els.banner.style.display = 'none'; });

    document.querySelectorAll('.grid-btn').forEach(btn => {
      btn.addEventListener('click', () => {
        document.querySelectorAll('.grid-btn').forEach(b => b.classList.remove('active'));
        btn.classList.add('active');
        state.grid = Number(btn.dataset.grid || 3);
        renderFeedGrid();
      });
    });
  }

  function init() {
    tickClock();
    setInterval(tickClock, 1000);
    wireEvents();
    initMap();
    renderDeviceList();
    renderZones();
    renderStats();
    renderAlerts();
    renderActiveStreams();
    renderFeedGrid();
    // Select first camera for a nice initial state
    if (state.cameras.length) selectDevice(state.cameras[0].id, { pan: false, openCard: true });

    setInterval(updateFeedClocks, 1000);
    setInterval(refreshMjpegOnly, 10000);
    setInterval(simulateTick, 4000);
    setInterval(simulateAlert, 18000);
    setInterval(pollState, 15000);
    // initial poll after load
    setTimeout(pollState, 1200);
    setTimeout(simulateAlert, 5000);
  }

  if (document.readyState === 'loading') document.addEventListener('DOMContentLoaded', init);
  else init();
})();
