/* SENTINEL — player.js : SentinelPlayer untuk tile live & detail kamera */
(function (global) {
  "use strict";

  function el(tag, cls, html) {
    var n = document.createElement(tag);
    if (cls) n.className = cls;
    if (html != null) n.innerHTML = html;
    return n;
  }

  function statusClass(status) {
    if (status === "online") return "dot-online";
    if (status === "offline") return "dot-offline";
    if (status === "maintenance") return "dot-maintenance";
    return "";
  }

  function badgeClass(status) {
    if (status === "online") return "badge-online";
    if (status === "offline") return "badge-offline";
    if (status === "maintenance") return "badge-maintenance";
    return "badge-neutral";
  }

  /* ---------- Status helper ---------- */
  function applyStatus(tile, status, label) {
    if (!tile) return;
    tile.dataset.status = status || "";
    var dot = tile.querySelector('[data-role="status-dot"]');
    if (dot) dot.className = "status-dot " + statusClass(status);
    var badge = tile.querySelector('[data-role="status-badge"]');
    if (badge) {
      badge.className = "badge " + badgeClass(status);
      if (label) badge.textContent = label;
    }
    tile.classList.toggle("is-offline", status === "offline");
    var body = tile.querySelector(".player-body");
    if (body) {
      if (status === "offline") {
        body.classList.add("player-offline");
        if (!body.querySelector(".offline-msg")) {
          var msg = el("div", "offline-msg");
          msg.innerHTML = "<strong>NO SIGNAL</strong><span>Kamera offline</span>";
          body.appendChild(msg);
        }
      } else {
        body.classList.remove("player-offline");
        var old = body.querySelector(".offline-msg");
        if (old) old.parentNode.removeChild(old);
      }
    }
  }

  /* ---------- Tile builder ---------- */
  function buildTile(cam, opts) {
    opts = opts || {};
    var tile = el("div", "player-tile");
    tile.id = "tile-" + cam.id;
    tile.dataset.cameraId = cam.id;

    var head = el("div", "player-head");
    head.innerHTML =
      '<span class="status-dot ' + statusClass(cam.status) + '" data-role="status-dot"></span>' +
      '<div class="player-title"><strong></strong><span></span></div>' +
      '<span class="badge ' + badgeClass(cam.status) + '" data-role="status-badge"></span>' +
      '<div class="player-actions">' +
      '<button type="button" data-action="fullscreen" title="Layar penuh">' +
      '<svg viewBox="0 0 24 24" width="15" height="15"><path d="M4 9V4h5M20 9V4h-5M4 15v5h5M20 15v5h-5"/></svg>' +
      "</button></div>";
    head.querySelector(".player-title strong").textContent = cam.name || cam.code || "Kamera";
    head.querySelector(".player-title span").textContent = (cam.code || "") + (cam.location ? " · " + cam.location : "");
    head.querySelector('[data-role="status-badge"]').textContent = cam.status_label || cam.status || "";

    var body = el("div", "player-body");
    var foot = el("div", "player-foot");
    foot.innerHTML =
      '<span data-role="foot-label">Tipe stream: ' + (cam.stream_type || "-").toUpperCase() + "</span>" +
      '<span class="player-clock"></span>';

    tile.appendChild(head);
    tile.appendChild(body);
    tile.appendChild(foot);
    return tile;
  }

  /* ---------- Mount ---------- */
  function mountTile(tile, cam, opts) {
    opts = opts || {};
    var body = tile.querySelector(".player-body");
    var footLabel = tile.querySelector('[data-role="foot-label"]');
    var clock = tile.querySelector(".player-clock");

    var timers = [];
    var hls = null;
    var video = null;
    var destroyed = false;

    function clearTimers() {
      timers.forEach(function (t) { clearTimeout(t); clearInterval(t); });
      timers = [];
    }

    function setClock() {
      if (!clock) return;
      var d = new Date();
      function p(n) { return n < 10 ? "0" + n : "" + n; }
      clock.textContent = "Sync " + p(d.getHours()) + ":" + p(d.getMinutes()) + ":" + p(d.getSeconds());
    }
    setClock();
    timers.push(setInterval(setClock, 1000));

    function clearBody() {
      clearTimers();
      if (hls) { try { hls.destroy(); } catch (e) {} hls = null; }
      if (video) { try { video.pause(); video.removeAttribute("src"); video.load(); } catch (e) {} video = null; }
      body.innerHTML = "";
      body.classList.remove("player-placeholder", "player-offline");
    }

    function placeholder(text) {
      body.classList.add("player-placeholder");
      body.textContent = text || "Menghubungkan…";
    }

    function snapshotLoop(url, intervalMs) {
      var img = el("img");
      img.alt = cam.name || "Stream";
      body.appendChild(img);
      var first = true;

      function load() {
        if (destroyed) return;
        var bust = url + (url.indexOf("?") >= 0 ? "&" : "?") + "t=" + Date.now();
        var probe = new Image();
        probe.onload = function () {
          if (destroyed) return;
          img.src = bust;
          body.classList.remove("player-placeholder");
          first = false;
          timers.push(setTimeout(load, intervalMs));
        };
        probe.onerror = function () {
          if (destroyed) return;
          if (first) placeholder("Menunggu sinyal…");
          timers.push(setTimeout(load, Math.max(intervalMs, 4000)));
        };
        probe.src = bust;
      }
      load();
    }

    function mountVideo(url, isHls) {
      video = el("video");
      video.muted = true;
      video.autoplay = true;
      video.playsInline = true;
      video.setAttribute("playsinline", "");
      video.addEventListener("loadeddata", function () {
        body.classList.remove("player-placeholder");
      });
      body.appendChild(video);

      if (isHls && global.Hls && global.Hls.isSupported()) {
        hls = new global.Hls({ liveDurationInfinity: true, lowLatencyMode: true });
        hls.loadSource(url);
        hls.attachMedia(video);
        hls.on(global.Hls.Events.ERROR, function (_, data) {
          if (data && data.fatal) {
            if (data.type === "networkError") { try { hls.startLoad(); } catch (e) {} }
            else if (data.type === "mediaError") { try { hls.recoverMediaError(); } catch (e) {} }
          }
        });
      } else {
        video.src = url;
      }
      var p = video.play();
      if (p && p.catch) p.catch(function () {});
    }

    function mountImage(url) {
      var img = el("img");
      img.alt = cam.name || "Stream";
      img.src = url;
      img.addEventListener("load", function () { body.classList.remove("player-placeholder"); });
      img.addEventListener("error", function () { placeholder("Menunggu sinyal…"); });
      body.appendChild(img);
    }

    function start() {
      clearBody();
      if (destroyed) return;

      var status = tile.dataset.status || cam.status;
      if (status === "offline" && !cam.is_demo) {
        applyStatus(tile, "offline", cam.status_label || "Offline");
        return;
      }

      var type = cam.stream_type || "hls";
      var url = cam.stream_url || "";
      var isDemo = !!cam.is_demo;
      var intervalMs = Math.max(2, parseInt(cam.snapshot_interval, 10) || 5) * 1000;
      var snapUrl = cam.snapshot_url || "";

      placeholder("Menghubungkan…");
      setClock();

      if (isDemo) {
        if (/\/mjpeg\/?$/.test(url) || type === "mjpeg") {
          mountImage(url || snapUrl);
        } else if (snapUrl) {
          snapshotLoop(snapUrl, intervalMs);
        } else {
          mountImage(url);
        }
        return;
      }

      if (type === "hls") {
        if (url.indexOf(".m3u8") >= 0 || /\.m3u8(\?|$)/.test(url)) {
          mountVideo(url, true);
        } else if (snapUrl) {
          snapshotLoop(snapUrl, intervalMs);
        } else {
          mountVideo(url, false);
        }
      } else if (type === "mp4") {
        mountVideo(url, false);
      } else if (type === "mjpeg") {
        mountImage(url);
      } else {
        /* snapshot / rtsp (relay/snapshot) */
        if (snapUrl) snapshotLoop(snapUrl, intervalMs);
        else if (url) mountImage(url);
      }
    }

    /* Fullscreen via button & double-click */
    function toggleFullscreen(ev) {
      if (ev) ev.stopPropagation();
      var target = tile;
      if (document.fullscreenElement) {
        document.exitFullscreen();
      } else if (target.requestFullscreen) {
        target.requestFullscreen();
      } else if (target.webkitRequestFullscreen) {
        target.webkitRequestFullscreen();
      }
    }

    var fsBtn = tile.querySelector('[data-action="fullscreen"]');
    if (fsBtn) fsBtn.addEventListener("click", toggleFullscreen);
    tile.addEventListener("dblclick", toggleFullscreen);

    if (footLabel) footLabel.textContent = "Tipe stream: " + String(cam.stream_type || "-").toUpperCase();

    start();
    applyStatus(tile, tile.dataset.status || cam.status, cam.status_label);

    return {
      camera: cam,
      reload: function () { start(); },
      destroy: function () {
        destroyed = true;
        clearBody();
      },
      toggleFullscreen: toggleFullscreen
    };
  }

  global.SentinelPlayer = {
    buildTile: buildTile,
    mountTile: mountTile,
    applyStatus: applyStatus
  };
})(window);
