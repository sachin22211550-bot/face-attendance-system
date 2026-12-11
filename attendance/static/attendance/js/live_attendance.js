/**
 * Live attendance page.
 *
 * Loop:  grab a frame from <video> -> draw it (downscaled) on a hidden canvas ->
 *        POST it as a JPEG data-URL to /api/recognize/ -> draw the returned
 *        bounding boxes + names on the overlay canvas -> wait -> repeat.
 *
 * The next frame is only sent after the previous response arrives, so slow
 * servers are never flooded.  Attendance itself is marked by the server
 * (once per student per day).
 */
(function () {
  const SEND_WIDTH = 480;     // frames are downscaled to this width before upload
  const INTERVAL_MS = 600;    // pause between frames
  const JPEG_QUALITY = 0.7;

  const url = document.getElementById('live-config').dataset.url;
  const csrf = document.querySelector('meta[name="csrf-token"]').content;
  const video = document.getElementById('video');
  const overlay = document.getElementById('overlay');
  const placeholder = document.getElementById('video-placeholder');
  const classSelect = document.getElementById('class-select');
  const btnStart = document.getElementById('btn-start');
  const btnStop = document.getElementById('btn-stop');
  const statusEl = document.getElementById('status');
  const logEl = document.getElementById('log');
  const newCountEl = document.getElementById('new-count');
  const grab = document.createElement('canvas');   // off-screen canvas used to capture frames

  let stream = null, running = false, timer = null, newCount = 0;
  const seen = new Set();                           // roll numbers already listed this session

  function setStatus(text, cls) {
    statusEl.textContent = text;
    statusEl.className = 'small ms-auto ' + (cls || 'text-muted');
  }

  async function start() {
    if (!navigator.mediaDevices || !navigator.mediaDevices.getUserMedia) {
      setStatus('Camera needs https:// or http://localhost', 'text-danger');
      return;
    }
    try {
      stream = await navigator.mediaDevices.getUserMedia({
        video: { width: { ideal: 1280 }, height: { ideal: 720 }, facingMode: 'user' }, audio: false });
    } catch (err) {
      setStatus('Camera error: ' + err.message, 'text-danger');
      return;
    }
    video.srcObject = stream;
    await video.play();
    placeholder.classList.add('d-none');
    btnStart.disabled = true;
    btnStop.disabled = false;
    classSelect.disabled = true;
    running = true;
    setStatus('Scanning...', 'text-success');
    tick();
  }

  function stop() {
    running = false;
    clearTimeout(timer);
    if (stream) { stream.getTracks().forEach(t => t.stop()); stream = null; }
    video.srcObject = null;
    overlay.getContext('2d').clearRect(0, 0, overlay.width, overlay.height);
    placeholder.classList.remove('d-none');
    btnStart.disabled = false;
    btnStop.disabled = true;
    classSelect.disabled = false;
    setStatus('Stopped');
  }

  async function tick() {
    if (!running) return;
    if (video.videoWidth) {
      grab.width = SEND_WIDTH;
      grab.height = Math.round(SEND_WIDTH * video.videoHeight / video.videoWidth);
      grab.getContext('2d').drawImage(video, 0, 0, grab.width, grab.height);
      try {
        const res = await fetch(url, {
          method: 'POST',
          headers: { 'Content-Type': 'application/json', 'X-CSRFToken': csrf },
          body: JSON.stringify({
            image: grab.toDataURL('image/jpeg', JPEG_QUALITY),
            class_name: classSelect.value,
            mark: true
          })
        });
        if (res.status === 401) { window.location.reload(); return; }   // session expired
        const data = await res.json();
        if (!res.ok) throw new Error(data.error || 'Server error');
        draw(data);
        data.faces.forEach(logFace);
        setStatus(data.faces.length ? data.faces.length + ' face(s) in view' : 'No face in view', 'text-success');
      } catch (err) {
        setStatus(err.message, 'text-danger');
      }
    }
    if (running) timer = setTimeout(tick, INTERVAL_MS);
  }

  /** Draw boxes + labels. Overlay has the same pixel size as the uploaded frame. */
  function draw(data) {
    overlay.width = data.frame.width;
    overlay.height = data.frame.height;
    const ctx = overlay.getContext('2d');
    ctx.clearRect(0, 0, overlay.width, overlay.height);
    ctx.lineWidth = 3;
    ctx.font = '600 14px sans-serif';
    ctx.textBaseline = 'top';
    data.faces.forEach(f => {
      const [top, right, bottom, left] = f.box;
      const color = f.matched ? '#198754' : '#dc3545';
      const label = f.matched ? `${f.name} (${f.roll_no})` : 'Unknown';
      ctx.strokeStyle = color;
      ctx.strokeRect(left, top, right - left, bottom - top);
      const w = ctx.measureText(label).width + 10;
      const y = top - 22 >= 0 ? top - 22 : bottom;      // keep the label inside the frame
      ctx.fillStyle = color;
      ctx.fillRect(left, y, w, 22);
      ctx.fillStyle = '#fff';
      ctx.fillText(label, left + 5, y + 4);
    });
  }

  /** Add a row to the side list the first time a student is seen in this session. */
  function logFace(f) {
    if (!f.matched || seen.has(f.roll_no)) return;
    seen.add(f.roll_no);
    document.getElementById('log-empty')?.remove();

    const li = document.createElement('li');
    li.className = 'list-group-item d-flex justify-content-between align-items-center';
    const text = document.createElement('div');
    const strong = document.createElement('strong');
    strong.textContent = f.name;
    const small = document.createElement('div');
    small.className = 'small text-muted';
    small.textContent = `${f.roll_no} · ${f.class_name} · ${f.time}`;
    text.append(strong, small);

    const badge = document.createElement('span');
    badge.className = 'badge ' + (f.newly_marked ? 'text-bg-success' : 'text-bg-secondary');
    badge.textContent = f.newly_marked ? 'Marked present' : 'Already marked';
    li.append(text, badge);
    logEl.prepend(li);

    if (f.newly_marked) { newCount += 1; newCountEl.textContent = newCount + ' new'; }
  }

  btnStart.addEventListener('click', start);
  btnStop.addEventListener('click', stop);
  window.addEventListener('beforeunload', () => stream && stream.getTracks().forEach(t => t.stop()));
})();
