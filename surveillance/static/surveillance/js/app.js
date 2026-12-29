/* SENTINEL — app.js : sidebar, jam, toast, konfirmasi, upload progress */
(function () {
  "use strict";

  /* ---------- Sidebar (mobile) ---------- */
  var shell = document.querySelector(".app-shell");
  var toggle = document.getElementById("menu-toggle");
  var scrim = document.getElementById("sidebar-scrim");

  function closeSidebar() {
    if (shell) shell.classList.remove("sidebar-open");
  }
  if (toggle && shell) {
    toggle.addEventListener("click", function () {
      shell.classList.toggle("sidebar-open");
    });
  }
  if (scrim) scrim.addEventListener("click", closeSidebar);
  document.addEventListener("keydown", function (e) {
    if (e.key === "Escape") closeSidebar();
  });

  /* ---------- Jam ---------- */
  var DAYS = ["Minggu", "Senin", "Selasa", "Rabu", "Kamis", "Jumat", "Sabtu"];
  var MONTHS = ["Januari", "Februari", "Maret", "April", "Mei", "Juni", "Juli", "Agustus", "September", "Oktober", "November", "Desember"];

  function pad(n) { return n < 10 ? "0" + n : "" + n; }

  var clockSide = document.getElementById("sidebar-clock");
  var dateSide = document.getElementById("sidebar-date");
  var clockTop = document.getElementById("topbar-clock");

  function tick() {
    var d = new Date();
    var time = pad(d.getHours()) + ":" + pad(d.getMinutes()) + ":" + pad(d.getSeconds());
    if (clockSide) clockSide.textContent = time;
    if (clockTop) clockTop.textContent = time;
    if (dateSide) {
      dateSide.textContent = DAYS[d.getDay()] + ", " + pad(d.getDate()) + " " + MONTHS[d.getMonth()] + " " + d.getFullYear();
    }
  }
  if (clockSide || clockTop || dateSide) {
    tick();
    setInterval(tick, 1000);
  }

  /* ---------- Toast ---------- */
  var stack = document.getElementById("toast-stack");
  if (stack) {
    var toasts = stack.querySelectorAll(".toast");
    toasts.forEach(function (toast) {
      var close = toast.querySelector(".toast-close");
      function dismiss() {
        toast.style.transition = "opacity .2s ease, transform .2s ease";
        toast.style.opacity = "0";
        toast.style.transform = "translateX(16px)";
        setTimeout(function () { if (toast.parentNode) toast.parentNode.removeChild(toast); }, 220);
      }
      if (close) close.addEventListener("click", dismiss);
      setTimeout(dismiss, 6500);
    });
  }

  /* ---------- Konfirmasi form ---------- */
  document.querySelectorAll("form[data-confirm]").forEach(function (form) {
    form.addEventListener("submit", function (e) {
      if (!window.confirm(form.getAttribute("data-confirm"))) e.preventDefault();
    });
  });

  /* ---------- Upload progress ---------- */
  var uploadForm = document.getElementById("upload-form");
  if (uploadForm && window.XMLHttpRequest) {
    uploadForm.addEventListener("submit", function (e) {
      var fileInput = uploadForm.querySelector('input[type="file"]');
      if (!fileInput || !fileInput.files || !fileInput.files.length) return;
      e.preventDefault();

      var progress = document.getElementById("upload-progress");
      var bar = document.getElementById("upload-bar");
      var text = document.getElementById("upload-text");
      var submit = document.getElementById("upload-submit");
      if (progress) progress.hidden = false;
      if (submit) submit.disabled = true;

      var xhr = new XMLHttpRequest();
      xhr.open("POST", uploadForm.action || window.location.href, true);
      xhr.setRequestHeader("X-Requested-With", "XMLHttpRequest");

      xhr.upload.addEventListener("progress", function (ev) {
        if (!ev.lengthComputable) return;
        var pct = Math.round((ev.loaded / ev.total) * 100);
        if (bar) bar.style.width = pct + "%";
        if (text) text.textContent = "Mengunggah… " + pct + "%";
      });

      xhr.addEventListener("load", function () {
        if (bar) bar.style.width = "100%";
        if (text) text.textContent = "Memproses…";
        if (xhr.status >= 200 && xhr.status < 400) {
          window.location.href = xhr.responseURL || window.location.href;
        } else {
          if (progress) progress.hidden = true;
          if (submit) submit.disabled = false;
          window.alert("Unggah gagal (kode " + xhr.status + "). Silakan coba lagi.");
        }
      });

      xhr.addEventListener("error", function () {
        if (progress) progress.hidden = true;
        if (submit) submit.disabled = false;
        window.alert("Terjadi kesalahan jaringan saat mengunggah.");
      });

      xhr.send(new FormData(uploadForm));
    });
  }
})();
