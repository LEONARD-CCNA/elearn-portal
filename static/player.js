// Tells the server which parts of the video were really played. Skipping ahead reports nothing for the part skipped.
const video = document.getElementById('video')
const label = document.getElementById('watched')
let from = null
let last = null

async function report() {
  if (from === null || last === null || last - from < 0.25) return
  const span = { from, to: last }
  from = last
  try {
    const res = await fetch(video.dataset.report, { method: 'POST', keepalive: true, headers: { 'content-type': 'application/json', 'x-csrftoken': video.dataset.token }, body: JSON.stringify(span) })
    const { share, done } = await res.json()
    if (label && share !== undefined) label.textContent = share >= 0.9 ? 'You have watched this video.' : `${Math.round(share * 100)}% watched`
    if (done && label && !label.dataset.done) label.dataset.done = 'yes'
  } catch {
    from = Math.min(from, span.from) // offline for a moment: send it with the next one
  }
}

if (video) {
  const saved = Number(video.dataset.position)
  video.addEventListener('loadedmetadata', () => { if (saved > 0 && saved < video.duration - 3) video.currentTime = saved }, { once: true })
  video.addEventListener('playing', () => { from ??= video.currentTime; last = video.currentTime })
  video.addEventListener('timeupdate', () => {
    if (video.seeking || from === null) return
    const now = video.currentTime
    if (now < last || now - last > 2 * video.playbackRate) { report(); from = now }
    last = now
    if (last - from >= 4) report()
  })
  video.addEventListener('seeking', () => { report(); from = null })
  video.addEventListener('seeked', () => { if (!video.paused) from = last = video.currentTime })
  video.addEventListener('pause', () => { report(); from = null })
  video.addEventListener('ended', () => { report(); from = null })
  addEventListener('pagehide', report)
}
