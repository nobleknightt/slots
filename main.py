import asyncio
from collections import defaultdict
from datetime import datetime, timedelta

import httpx
from fastapi import FastAPI
from fastapi.responses import HTMLResponse, Response, StreamingResponse

DAYS_TO_FETCH = 15
BATCH = 3

app = FastAPI()


async def fetch_slots(client: httpx.AsyncClient, date_str: str) -> list:
    dt = datetime.strptime(date_str, "%Y-%m-%d")
    weekday = dt.strftime("%A").upper()

    url = (
        "https://manager.roarsports.in/customer/dashboard/widget/27/Badminton"
        f"?orgId=3&day={weekday}&startDate={date_str}"
    )

    r = await client.get(
        url,
        headers={
            "accept": "application/json",
            "user-agent": "Mozilla/5.0",
            "origin": "https://sportsfoundry.roarsports.in",
            "referer": "https://sportsfoundry.roarsports.in/",
        },
        timeout=30,
    )
    r.raise_for_status()
    return r.json().get("data", [])


async def fetch_day(client: httpx.AsyncClient, date_str: str) -> dict:
    schedule = defaultdict(dict)
    t0 = asyncio.get_event_loop().time()
    try:
        data = await fetch_slots(client, date_str)
        for item in data:
            name = item.get("resource", {}).get("name", "")
            court = name.split("-")[-1].strip()
            for s in item.get("slots", []):
                t = s.get("startTime")
                schedule[t][court] = s.get("isBooked") == "NO"
        elapsed = asyncio.get_event_loop().time() - t0
        print(f"[OK] {date_str}: {elapsed:.2f}s")
    except httpx.HTTPStatusError as e:
        elapsed = asyncio.get_event_loop().time() - t0
        print(f"[ERROR] {date_str}: HTTP {e.response.status_code} ({elapsed:.2f}s)")
    except Exception as e:
        elapsed = asyncio.get_event_loop().time() - t0
        print(f"[ERROR] {date_str}: {type(e).__name__} ({elapsed:.2f}s)")

    return dict(schedule)


def fmt(t: str) -> str:
    return datetime.strptime(t, "%H:%M:%S").strftime("%I:%M%p").lstrip("0").lower()


def slot_summary(schedule: dict) -> tuple[int, int]:
    total = sum(len(slots) for slots in schedule.values())
    free = sum(1 for slots in schedule.values() for v in slots.values() if v)
    return free, total


def build_matrix(schedule: dict) -> str:
    times = sorted(schedule.keys(), key=lambda x: datetime.strptime(x, "%H:%M:%S"))
    courts = sorted({c for slots in schedule.values() for c in slots})
    cols = len(times)

    html = f'<div class="matrix" style="grid-template-columns: repeat({cols}, 52px);">'
    for t in times:
        html += f"<div class='time'>{fmt(t)}</div>"
    for c in courts:
        for t in times:
            free = schedule.get(t, {}).get(c, False)
            cls = "free" if free else "booked"
            html += f"<div class='cell {cls}'>{c}</div>"
    html += "</div>"
    return html


def build_card(date_str: str, sched: dict, index: int = 0) -> str:
    label = datetime.strptime(date_str, "%Y-%m-%d").strftime("%b %d · %A")
    free, total = slot_summary(sched)
    matrix = build_matrix(sched) if sched else "<p class='empty'>No slots found.</p>"

    return f"""
<div class="card" style="animation-delay:{index * 60}ms">
    <div class="card-header">
        <div class="card-title">
            <svg class="cal-icon" xmlns="http://www.w3.org/2000/svg"
                viewBox="0 0 24 24" fill="none" stroke="currentColor"
                stroke-width="2" stroke-linecap="round" stroke-linejoin="round">
                <path d="M8 2v4"/><path d="M16 2v4"/>
                <rect width="18" height="18" x="3" y="4" rx="2"/>
                <path d="M3 10h18"/>
            </svg>
            {label}
        </div>
        <div class="card-meta">{free} of {total} available</div>
    </div>
    <hr class="sep"/>
    <div class="body">{matrix}</div>
</div>"""


def build_skeletons(n: int) -> str:
    skeletons = ""
    for _ in range(n):
        skeletons += """
<div class="skeleton">
    <div class="skeleton-header">
        <div class="skel skel-title"></div>
        <div class="skel skel-meta"></div>
    </div>
    <hr class="sep"/>
    <div class="skel-body">
        <div class="skel skel-cell" style="width:52px"></div>
        <div class="skel skel-cell" style="width:38px"></div>
        <div class="skel skel-cell" style="width:38px"></div>
        <div class="skel skel-cell" style="width:38px"></div>
        <div class="skel skel-cell" style="width:38px"></div>
        <div class="skel skel-cell" style="width:38px"></div>
    </div>
</div>"""
    return skeletons


PAGE_TEMPLATE = """\
<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="UTF-8"/>
<meta name="viewport" content="width=device-width, initial-scale=1.0"/>
<title>Badminton</title>
<link rel="icon" href="/favicon.ico" type="image/svg+xml"/>
<link href="https://fonts.googleapis.com/css2?family=Google+Sans:wght@400;500;600;700&display=swap" rel="stylesheet">
<style>
:root {
  --background: oklch(0.145 0 0);
  --foreground: oklch(0.985 0 0);
  --card: oklch(0.205 0 0);
  --muted: oklch(0.269 0 0);
  --muted-fg: oklch(0.60 0 0);
  --primary: oklch(0.448 0.119 151.328);
  --primary-fg: oklch(0.982 0.018 155.826);
  --border: oklch(1 0 0 / 8%);
  --radius: 0.5rem;
}
*, *::before, *::after { box-sizing: border-box; }
body {
  margin: 0;
  padding: 20px 16px 32px;
  font-family: "Google Sans", sans-serif;
  background: var(--background);
  color: var(--foreground);
  min-height: 100vh;
}
.topbar {
  display: flex;
  flex-direction: column;
  gap: 10px;
  margin-bottom: 18px;
}
.topbar-row {
  display: flex;
  align-items: center;
  justify-content: space-between;
}
@media (min-width: 600px) {
  .topbar { flex-direction: row; gap: 24px; }
  .topbar-row:first-child { flex: 1; }
  .topbar-row:last-child { gap: 16px; }
}
.title { font-size: 0.95rem; font-weight: 700; letter-spacing: 0.01em; }
.note { display: flex; align-items: center; gap: 5px; font-size: 0.68rem; color: var(--muted-fg); }
.note-icon { width: 11px; height: 11px; opacity: 0.7; flex-shrink: 0; }
.legend { display: flex; gap: 12px; font-size: 0.78rem; color: var(--muted-fg); }
.legend-item { display: flex; align-items: center; gap: 5px; }
.dot { width: 7px; height: 7px; border-radius: 999px; flex-shrink: 0; }
.dot.free   { background: var(--primary); }
.dot.booked { background: var(--muted); }

#status {
  display: inline-flex; align-items: center; gap: 6px;
  font-size: 0.68rem; color: var(--muted-fg);
  padding: 3px 10px; border-radius: 999px;
  border: 1px solid var(--border);
  transition: opacity 0.4s;
}
#status.hidden { opacity: 0; pointer-events: none; }
.pulse {
  width: 6px; height: 6px; border-radius: 999px;
  background: var(--primary);
  animation: pulse 1.4s ease-in-out infinite;
}
@keyframes pulse {
  0%, 100% { opacity: 1; transform: scale(1); }
  50%       { opacity: 0.4; transform: scale(0.7); }
}

.card {
  background: var(--card);
  border: 1px solid var(--border);
  border-radius: var(--radius);
  margin-bottom: 10px; overflow: hidden;
  opacity: 0; transform: translateY(8px);
  animation: fadeUp 0.35s ease forwards;
}
@keyframes fadeUp { to { opacity: 1; transform: translateY(0); } }
.card-header {
  display: flex; align-items: center;
  justify-content: space-between; padding: 10px 14px;
}
.card-title { display: flex; align-items: center; gap: 7px; font-weight: 600; font-size: 0.85rem; }
.card-meta { font-size: 0.68rem; color: var(--muted-fg); font-weight: 500; }
.cal-icon { width: 13px; height: 13px; opacity: 0.7; flex-shrink: 0; }
.sep { height: 1px; border: none; background: var(--border); margin: 0; }
.body {
  overflow-x: auto; padding: 14px 16px 16px;
  scrollbar-width: thin; scrollbar-color: var(--muted) transparent;
}
.body::-webkit-scrollbar { height: 5px; }
.body::-webkit-scrollbar-thumb { background: var(--muted); border-radius: 999px; }
.matrix { display: grid; gap: 8px 10px; width: max-content; align-items: center; }
.time { font-size: 0.68rem; font-weight: 600; min-width: 52px; text-align: center; color: var(--muted-fg); letter-spacing: 0.01em; }
.cell {
  min-width: 38px; height: 28px;
  border-radius: calc(var(--radius) - 2px);
  display: flex; align-items: center; justify-content: center;
  font-size: 0.6rem; font-weight: 700; letter-spacing: 0.02em;
}
.free   { background: var(--primary); color: var(--primary-fg); }
.booked { background: var(--muted);   color: var(--muted-fg); }
.empty  { color: var(--muted-fg); font-size: 0.78rem; padding: 8px 0; }

.skeleton {
  background: var(--card);
  border: 1px solid var(--border);
  border-radius: var(--radius);
  margin-bottom: 10px;
  overflow: hidden;
}
.skeleton-header {
  display: flex; align-items: center;
  justify-content: space-between; padding: 10px 14px;
}
.skel {
  background: var(--muted);
  border-radius: 4px;
  animation: shimmer 1.4s ease-in-out infinite;
}
@keyframes shimmer {
  0%, 100% { opacity: 0.3; }
  50%       { opacity: 0.7; }
}
.skel-title { width: 120px; height: 12px; }
.skel-meta  { width: 80px;  height: 10px; }
.skel-body  { padding: 14px 16px 16px; display: flex; gap: 10px; }
.skel-cell  { height: 28px; border-radius: calc(var(--radius) - 2px); flex-shrink: 0; }
</style>
</head>
<body>

<div class="topbar">
  <div class="topbar-row">
    <div class="title">🏸 Badminton</div>
    <span id="status"><span class="pulse"></span>Loading…</span>
  </div>
  <div class="topbar-row">
    <div class="note">
      <svg class="note-icon" xmlns="http://www.w3.org/2000/svg" viewBox="0 0 24 24"
        fill="none" stroke="currentColor" stroke-width="2"
        stroke-linecap="round" stroke-linejoin="round">
        <circle cx="12" cy="12" r="10"/>
        <path d="M12 16v-4"/><path d="M12 8h.01"/>
      </svg>
      labels denote slot start times
    </div>
    <div class="legend">
      <div class="legend-item"><span class="dot free"></span>Available</div>
      <div class="legend-item"><span class="dot booked"></span>Booked</div>
    </div>
  </div>
</div>

<div id="cards">__SKELETONS__</div>

<script>
(function () {
  const container = document.getElementById('cards');
  const status    = document.getElementById('status');

  const es = new EventSource('/stream');

  es.addEventListener('card', e => {
    // Replace next skeleton with real card, or append if none left
    const skeleton = container.querySelector('.skeleton');
    const div = document.createElement('div');
    div.innerHTML = e.data;
    const card = div.firstElementChild;
    if (skeleton) {
      container.replaceChild(card, skeleton);
    } else {
      container.appendChild(card);
    }
  });

  es.addEventListener('done', () => {
    // Remove any remaining skeletons
    container.querySelectorAll('.skeleton').forEach(el => el.remove());
    es.close();
    status.classList.add('hidden');
  });

  es.onerror = () => {
    container.querySelectorAll('.skeleton').forEach(el => el.remove());
    es.close();
    status.classList.add('hidden');
  };
})();
</script>
</body>
</html>
"""


@app.get("/favicon.ico")
async def favicon():
    svg = (
        '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 100 100">'
        '<text y=".9em" font-size="90">🏸</text>'
        "</svg>"
    )
    return Response(content=svg, media_type="image/svg+xml")


@app.get("/", response_class=HTMLResponse)
async def index():
    return PAGE_TEMPLATE.replace("__SKELETONS__", build_skeletons(DAYS_TO_FETCH))


@app.get("/stream")
async def stream():
    today = datetime.now().date()
    dates = [
        (today + timedelta(days=i)).strftime("%Y-%m-%d") for i in range(DAYS_TO_FETCH)
    ]

    async def event_generator():
        async with httpx.AsyncClient() as client:
            for batch_start in range(0, len(dates), BATCH):
                batch_dates = dates[batch_start : batch_start + BATCH]
                results = await asyncio.gather(
                    *[fetch_day(client, d) for d in batch_dates],
                    return_exceptions=True,
                )
                for i, (d, sched) in enumerate(
                    zip(batch_dates, results), start=batch_start
                ):
                    if isinstance(sched, Exception):
                        print(f"[ERROR] {d}: {type(sched).__name__}: {sched}")
                        sched = {}
                    card = build_card(d, sched, index=i)
                    card_oneliner = card.replace("\n", " ").replace("\r", "")
                    yield f"event: card\ndata: {card_oneliner}\n\n"

        yield "event: done\ndata: done\n\n"

    return StreamingResponse(
        event_generator(),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache",
            "X-Accel-Buffering": "no",
        },
    )
