/**
 * Student registration page: webcam capture (or image upload fallback).
 *
 * The captured frame is drawn on a hidden <canvas>, converted to a JPEG
 * data-URL and placed in <input name="image_data">, which the Django view
 * decodes and passes to face_recognition.
 *
 * NOTE: browsers only allow camera access on https:// or http://localhost.
 */
(function () {
  const video = document.getElementById('video');
  const snapshot = document.getElementById('snapshot');
  const btnStart = document.getElementById('btn-start');
  const btnCapture = document.getElementById('btn-capture');
  const btnRetake = document.getElementById('btn-retake');
  const hidden = document.getElementById('image-data');
  const fileInput = document.getElementById('image-file');
  const preview = document.getElementById('upload-preview');
  const form = document.getElementById('register-form');
  let stream = null;

  async function startCamera() {
    if (!navigator.mediaDevices || !navigator.mediaDevices.getUserMedia) {
      alert('Camera access is not available. Use http://localhost:8000 (or HTTPS), or upload a photo instead.');
      return;
    }
    try {
      stream = await navigator.mediaDevices.getUserMedia({
        video: { width: { ideal: 640 }, height: { ideal: 480 }, facingMode: 'user' }, audio: false });
      video.srcObject = stream;
      video.classList.remove('d-none');
      snapshot.classList.add('d-none');
      btnCapture.disabled = false;
      btnStart.textContent = 'Camera on';
      btnStart.disabled = true;
    } catch (err) {
      alert('Could not open the camera: ' + err.message + '\nYou can upload a photo instead.');
    }
  }

  function stopCamera() {
    if (stream) { stream.getTracks().forEach(t => t.stop()); stream = null; }
  }

  function capture() {
    if (!video.videoWidth) return;
    const canvas = document.createElement('canvas');
    canvas.width = video.videoWidth;
    canvas.height = video.videoHeight;
    canvas.getContext('2d').drawImage(video, 0, 0);
    const dataUrl = canvas.toDataURL('image/jpeg', 0.92);
    hidden.value = dataUrl;
    snapshot.src = dataUrl;
    snapshot.classList.remove('d-none');
    video.classList.add('d-none');
    btnCapture.disabled = true;
    btnRetake.classList.remove('d-none');
    fileInput.value = '';          // a webcam capture replaces any selected file
    preview.classList.add('d-none');
  }

  function retake() {
    hidden.value = '';
    snapshot.classList.add('d-none');
    video.classList.remove('d-none');
    btnCapture.disabled = false;
    btnRetake.classList.add('d-none');
  }

  fileInput.addEventListener('change', () => {
    const file = fileInput.files[0];
    if (!file) { preview.classList.add('d-none'); return; }
    hidden.value = '';             // an uploaded file replaces any webcam capture
    preview.src = URL.createObjectURL(file);
    preview.classList.remove('d-none');
  });

  form.addEventListener('submit', (e) => {
    if (!hidden.value && !fileInput.files.length) {
      e.preventDefault();
      alert('Please capture a face photo with the webcam or upload one.');
      return;
    }
    stopCamera();
  });

  btnStart.addEventListener('click', startCamera);
  btnCapture.addEventListener('click', capture);
  btnRetake.addEventListener('click', retake);
  window.addEventListener('beforeunload', stopCamera);
})();
