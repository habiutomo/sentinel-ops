/* SENTINEL — playback.js : pemutar rekaman + timeline */
(function () {
  "use strict";

  var dataEl = document.getElementById("playback-data");
  var video = document.getElementById("pb-video");
  if (!dataEl || !video) return;

  var items = [];
  try { items = JSON.parse(dataEl.textContent) || []; } catch (e) { items = []; }

  var DAY = 86400;
  var timeline = document.getElementById("pb-timeline");
  var track = document.getElementById("pb-track");
  var playhead = document.getElementById("pb-playhead");
  var hoursEl = document.getElementById("pb-hours");
  var playlist = document.getElementById("pb-playlist");
  var emptyEl = document.getElementById("pb-empty");
  var errorEl = document.getElementById("pb-error");
  var errorMsg = document.getElementById("pb-error-msg");

  var npCamera = document.getElementById("pb-np-camera");
  var npTitle = document.getElementById("pb-np-title");
  var npMeta = document.getElementById("pb-np-meta");
  var btnPrev = document.getElementById("pb-prev");
  var btnNext = document.getElementById("pb-next");
  var speedSel = document.getElementById("pb-speed");
  var linkDownload = document.getElementById("pb-download");
  var btnFullscreen = document.getElementById("pb-fullscreen");
  var stage = document.querySelector(".pb-stage");

  var currentIndex = -1;
  var blocks = [];
  var rows = [];

  function pad(n) { return n < 10 ? "0" + n : "" + n; }

  /* ---------- Hours ruler ---------- */
  if (hoursEl) {
    hoursEl.innerHTML = "";
    for (var h = 0; h <= 24; h += 2) {
      var s = document.createElement("span");
      s.textContent = pad(h) + ":00";
      hoursEl.appendChild(s);
    }
  }

  /* ---------- Timeline blocks & playlist ---------- */
  function buildTimeline() {
    if (!track || !playlist) return;
    track.innerHTML = "";
    playlist.innerHTML = "";
    blocks = [];
    rows = [];

    if (emptyEl) emptyEl.hidden = items.length > 0;

    items.forEach(function (item, idx) {
      var start = Math.max(0, Number(item.start_sec) || 0);
      var end = Math.min(DAY, Number(item.end_sec) || start + 5);
      var left = (start / DAY) * 100;
      var width = Math.max(0.25, ((end - start) / DAY) * 100);

      var block = document.createElement("button");
      block.type = "button";
      block.className = "timeline-block";
      block.style.left = left + "%";
      block.style.width = width + "%";
      block.title = item.camera_code + " · " + item.title + " (" + item.start_label + ", " + item.duration_display + ")";
      block.addEventListener("click", function () { select(idx, true); });
      track.appendChild(block);
      blocks.push(block);

      var row = document.createElement("button");
      row.type = "button";
      row.className = "pb-item";
      row.innerHTML =
        '<span class="pb-item-top"><span class="pb-item-title"></span>' +
        '<span class="code-tag"></span></span>' +
        '<span class="pb-item-meta"></span>';
      row.querySelector(".pb-item-title").textContent = item.title || "Rekaman";
      row.querySelector(".code-tag").textContent = item.camera_code || "";
      row.querySelector(".pb-item-meta").textContent =
        item.start_label + " · " + item.duration_display + " · " + item.size_display + " · " + (item.source || "");
      row.addEventListener("click", function () { select(idx, true); });
      playlist.appendChild(row);
      rows.push(row);
    });
  }

  function hideError() {
    if (errorEl) errorEl.hidden = true;
  }
  function showError(msg) {
    if (errorEl) errorEl.hidden = false;
    if (errorMsg && msg) errorMsg.textContent = msg;
  }

  function updatePlayhead() {
    if (!playhead) return;
    if (currentIndex < 0) { playhead.hidden = true; return; }
    var item = items[currentIndex];
    var base = Math.max(0, Number(item.start_sec) || 0);
    var dur = item.duration || 0;
    var t = base + (video.currentTime || 0);
    if (dur > 0) t = Math.min(t, Number(item.end_sec) || base + dur);
    t = Math.max(0, Math.min(DAY, t));
    playhead.hidden = false;
    playhead.style.left = (t / DAY * 100) + "%";
  }

  function select(idx, autoplay) {
    if (idx < 0 || idx >= items.length) return;
    currentIndex = idx;
    var item = items[idx];

    blocks.forEach(function (b, i) { b.classList.toggle("active", i === idx); });
    rows.forEach(function (r, i) { r.classList.toggle("active", i === idx); });

    if (emptyEl) emptyEl.hidden = true;
    hideError();

    if (npCamera) npCamera.textContent = (item.camera_code || "") + " · " + (item.camera || "");
    if (npTitle) npTitle.textContent = item.title || "Rekaman";
    if (npMeta) {
      npMeta.textContent = item.date_label + " " + item.start_label + " · " + item.duration_display + " · " + item.size_display;
    }
    if (linkDownload) {
      linkDownload.href = item.download_url || item.url;
      linkDownload.setAttribute("download", "");
    }

    video.src = item.url;
    video.currentTime = 0;
    if (speedSel) video.playbackRate = parseFloat(speedSel.value) || 1;
    if (autoplay !== false) {
      var p = video.play();
      if (p && p.catch) p.catch(function () {});
    }

    if (item.id) {
      try { history.replaceState(null, "", "#rec-" + item.id); } catch (e) {}
    }
  }

  /* ---------- Video events ---------- */
  video.addEventListener("timeupdate", updatePlayhead);
  video.addEventListener("play", updatePlayhead);
  video.addEventListener("loadedmetadata", updatePlayhead);
  video.addEventListener("ended", function () {
    if (currentIndex < items.length - 1) select(currentIndex + 1, true);
  });
  video.addEventListener("error", function () {
    if (currentIndex < 0) return;
    showError("Berkas mungkin hilang atau formatnya tidak didukung browser.");
  });

  if (btnPrev) {
    btnPrev.addEventListener("click", function () {
      if (currentIndex > 0) select(currentIndex - 1, true);
    });
  }
  if (btnNext) {
    btnNext.addEventListener("click", function () {
      if (currentIndex < items.length - 1) select(currentIndex + 1, true);
    });
  }

  if (speedSel) {
    speedSel.addEventListener("change", function () {
      var rate = parseFloat(speedSel.value) || 1;
      video.playbackRate = rate;
    });
  }

  if (btnFullscreen && stage) {
    btnFullscreen.addEventListener("click", function () {
      if (document.fullscreenElement) {
        document.exitFullscreen();
      } else if (stage.requestFullscreen) {
        stage.requestFullscreen();
      } else if (stage.webkitRequestFullscreen) {
        stage.webkitRequestFullscreen();
      }
    });
  }

  document.addEventListener("keydown", function (e) {
    var tag = (e.target && e.target.tagName) || "";
    if (/^(INPUT|SELECT|TEXTAREA)$/.test(tag)) return;
    if (e.key === "ArrowLeft") {
      if (currentIndex > 0) { e.preventDefault(); select(currentIndex - 1, true); }
    } else if (e.key === "ArrowRight") {
      if (currentIndex < items.length - 1) { e.preventDefault(); select(currentIndex + 1, true); }
    }
  });

  /* ---------- Init ---------- */
  buildTimeline();

  if (items.length) {
    var initial = -1;
    var hash = window.location.hash || "";
    var m = hash.match(/^#rec-(\d+)$/);
    if (m) {
      var targetId = parseInt(m[1], 10);
      items.forEach(function (it, i) { if (initial < 0 && Number(it.id) === targetId) initial = i; });
    }
    if (initial < 0) initial = 0;
    select(initial, false);
  } else {
    if (playhead) playhead.hidden = true;
    if (emptyEl) emptyEl.hidden = false;
  }
})();
