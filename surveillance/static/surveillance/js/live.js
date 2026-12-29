/* SENTINEL — live.js : grid live monitor multi-kamera */
(function () {
  "use strict";

  var grid = document.getElementById("live-grid");
  if (!grid || !window.SentinelPlayer) return;

  var dataEl = document.getElementById("cameras-data");
  if (!dataEl) return;

  var cameras = [];
  try { cameras = JSON.parse(dataEl.textContent) || []; } catch (e) { cameras = []; }

  var controllers = [];

  function render() {
    controllers.forEach(function (c) { c.destroy(); });
    controllers = [];
    grid.innerHTML = "";

    cameras.forEach(function (cam) {
      var tile = window.SentinelPlayer.buildTile(cam);
      /* LIVE tag on stream */
      var body = tile.querySelector(".player-body");
      if (body) {
        var tag = document.createElement("span");
        tag.className = "live-tag";
        tag.textContent = "● LIVE";
        body.appendChild(tag);
      }
      grid.appendChild(tile);
      var ctrl = window.SentinelPlayer.mountTile(tile, cam);
      controllers.push(ctrl);
    });
  }

  render();

  /* Layout switch */
  var switchEl = document.getElementById("layout-switch");
  if (switchEl) {
    var buttons = switchEl.querySelectorAll("button[data-cols]");
    function applyLayout(cols) {
      grid.classList.remove("cols-1", "cols-2", "cols-3", "cols-4");
      grid.classList.add("cols-" + cols);
      buttons.forEach(function (b) {
        b.classList.toggle("active", b.getAttribute("data-cols") === String(cols));
      });
    }
    buttons.forEach(function (btn) {
      btn.addEventListener("click", function () {
        applyLayout(btn.getAttribute("data-cols"));
      });
    });
    var activeBtn = switchEl.querySelector("button.active");
    if (activeBtn) applyLayout(activeBtn.getAttribute("data-cols"));
  }

  /* Reload all */
  var reloadBtn = document.getElementById("reload-all");
  if (reloadBtn) {
    reloadBtn.addEventListener("click", function () {
      controllers.forEach(function (c) { c.reload(); });
    });
  }

  /* Poll status kamera */
  var STATUS_URL = "/api/kamera/status/";
  function poll() {
    fetch(STATUS_URL, { headers: { "Accept": "application/json" }, credentials: "same-origin" })
      .then(function (r) { return r.ok ? r.json() : null; })
      .then(function (data) {
        if (!data || !data.cameras) return;
        var byId = {};
        data.cameras.forEach(function (c) { byId[c.id] = c; });

        cameras.forEach(function (cam, i) {
          var fresh = byId[cam.id];
          if (!fresh) return;
          var tile = document.getElementById("tile-" + cam.id);
          if (!tile) return;
          var prev = tile.dataset.status;
          window.SentinelPlayer.applyStatus(tile, fresh.status, fresh.status_label);
          if (prev && prev !== fresh.status && controllers[i]) {
            controllers[i].reload();
          }
        });

        var badge = document.getElementById("nav-pending-badge");
        if (badge && typeof data.pending_events === "number") {
          badge.textContent = data.pending_events;
        }
      })
      .catch(function () {});
  }
  setInterval(poll, 15000);
})();
