const databaseName = 'studio-interview-audio';
const storeName = 'answers';
const durationLimitMs = 5 * 60 * 1000;
const byteLimit = 12 * 1024 * 1024;

function openAudioDatabase() {
  return new Promise((resolve, reject) => {
    const request = indexedDB.open(databaseName, 1);
    request.onupgradeneeded = () => request.result.createObjectStore(storeName);
    request.onsuccess = () => resolve(request.result);
    request.onerror = () => reject(request.error);
  });
}

async function recordings(mode, callback) {
  const database = await openAudioDatabase();
  try {
    return await new Promise((resolve, reject) => {
      const transaction = database.transaction(storeName, mode);
      const request = callback(transaction.objectStore(storeName));
      transaction.oncomplete = () => resolve(request.result);
      transaction.onabort = () => reject(transaction.error || request.error);
    });
  } finally {
    database.close();
  }
}

function create(tag, text) {
  const element = document.createElement(tag);
  element.textContent = text || '';
  if (tag === 'button') element.type = 'button';
  return element;
}

function extension(mimeType) {
  if (mimeType.includes('mp4') || mimeType.includes('aac')) return 'm4a';
  if (mimeType.includes('ogg')) return 'ogg';
  if (mimeType.includes('wav')) return 'wav';
  return 'webm';
}

// The key identifies a question in one interview. Each browser profile retains one recording per key.
export function mountVoice(container, key, history = false) {
  const section = create('div');
  section.className = 'interview-voice';
  const title = create('h3', 'English answer recording');
  const storage = create('p', 'Saved to this browser. Download a copy to keep it elsewhere.');
  const start = create('button', 'Start recording');
  const stop = create('button', 'Stop and save');
  const save = create('a', 'Download recording');
  const remove = create('button', 'Delete recording');
  const playback = create('audio');
  playback.controls = true;
  playback.preload = 'metadata';
  playback.setAttribute('aria-label', 'Recorded English answer');
  const status = create('p', 'Looking for saved audio…');
  status.setAttribute('role', 'status');
  const controls = create('div');
  controls.className = 'row interview-voice-controls';
  controls.append(start, stop, save, remove);
  section.append(title, storage, controls, playback, status);
  container.replaceChildren(section);

  const supported = typeof MediaRecorder === 'function' && typeof navigator.mediaDevices?.getUserMedia === 'function';
  let ready = false;
  let active = false;
  let disposed = false;
  let recorder;
  let stream;
  let limitTimer;
  let objectURL;

  function release() {
    clearTimeout(limitTimer);
    stream?.getTracks().forEach(track => track.stop());
    stream = undefined;
  }

  function renderControls() {
    start.hidden = history;
    start.disabled = !ready || active || !supported;
    stop.hidden = history || recorder?.state !== 'recording';
    save.hidden = remove.hidden = playback.hidden = !objectURL;
    remove.disabled = active;
  }

  function setPlayback(blob) {
    playback.pause();
    playback.removeAttribute('src');
    save.removeAttribute('href');
    if (objectURL) URL.revokeObjectURL(objectURL);
    objectURL = blob ? URL.createObjectURL(blob) : undefined;
    if (objectURL) {
      playback.src = objectURL;
      save.href = objectURL;
      save.download = 'interview-answer.' + extension(blob.type);
    }
    renderControls();
  }

  function finish() {
    clearTimeout(limitTimer);
    if (recorder?.state === 'recording') recorder.stop();
    release();
    renderControls();
  }

  renderControls();
  recordings('readonly', store => store.get(key)).then(blob => {
    if (disposed) return;
    ready = true;
    setPlayback(blob);
    if (history) status.textContent = blob ? 'Saved recording' : 'No recording for this answer.';
    else if (!supported) status.textContent = 'Recording requires microphone support on HTTPS or localhost.';
    else status.textContent = blob ? 'Starting a new recording replaces this file when the new audio is saved.' : 'Record up to five minutes. Select Stop and save before closing the tab.';
  }).catch(() => {
    if (!disposed) status.textContent = 'Browser storage is unavailable. Check site storage permissions.';
  });

  start.onclick = async () => {
    if (!ready || active || disposed || !supported || history) return;
    active = true;
    renderControls();
    status.textContent = 'Waiting for microphone permission…';
    try {
      const mediaStream = await navigator.mediaDevices.getUserMedia({audio: true});
      if (disposed) {
        mediaStream.getTracks().forEach(track => track.stop());
        return;
      }
      stream = mediaStream;
      const chunks = [];
      let bytes = 0;
      let recordError;
      recorder = new MediaRecorder(stream);
      recorder.ondataavailable = ({data}) => {
        if (!data.size) return;
        bytes += data.size;
        if (bytes > byteLimit) {
          recordError = 'Recording exceeded the storage limit. Try a shorter answer.';
          finish();
        } else chunks.push(data);
      };
      recorder.onerror = () => {
        recordError = 'The browser could not finish recording.';
        finish();
      };
      recorder.onstop = async () => {
        release();
        recorder = undefined;
        renderControls();
        try {
          if (recordError) throw Error(recordError);
          if (!chunks.length) throw Error('No audio was captured. Try recording again.');
          const blob = new Blob(chunks, {type: chunks[0].type || 'audio/webm'});
          await recordings('readwrite', store => store.put(blob, key));
          if (!disposed) {
            setPlayback(blob);
            status.textContent = 'Recording saved in this browser.';
          }
        } catch (error) {
          if (!disposed) status.textContent = error?.message || 'The browser could not save audio.';
        } finally {
          active = false;
          renderControls();
        }
      };
      recorder.start(1000);
      limitTimer = setTimeout(finish, durationLimitMs);
      status.textContent = 'Recording… Select Stop and save when you finish.';
      renderControls();
    } catch (error) {
      release();
      recorder = undefined;
      active = false;
      if (disposed) return;
      status.textContent = error?.name === 'NotAllowedError' ?
        'Microphone access was denied. Change the site permission to record.' :
        'Microphone unavailable. Check the selected input device.';
      renderControls();
    }
  };
  stop.onclick = finish;
  remove.onclick = async () => {
    if (active || !objectURL || disposed) return;
    active = true;
    renderControls();
    try {
      await recordings('readwrite', store => store.delete(key));
      if (!disposed) {
        setPlayback(undefined);
        status.textContent = 'Recording deleted from this browser.';
      }
    } catch {
      if (!disposed) status.textContent = 'The browser could not delete this recording.';
    } finally {
      active = false;
      renderControls();
    }
  };
  window.addEventListener('pagehide', finish);

  return () => {
    if (disposed) return;
    disposed = true;
    window.removeEventListener('pagehide', finish);
    finish();
    setPlayback(undefined);
    section.remove();
  };
}

export const clearAudio = () => recordings('readwrite', store => store.clear());
