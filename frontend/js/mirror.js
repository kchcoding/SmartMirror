// 스마트미러 화면 로직. 프레임워크 없이 순수 JS (빌드 과정 없음).
// 흐름:  /api/state    를 1분마다  → 위젯 그리기 (날씨/일정/코디/버스/알림)
//        /api/sensors  를 2초마다  → 사람 감지(PIR)로 화면 ON/OFF, 실내 온습도
//        /api/briefing 를 30분마다 → 하단 LLM 브리핑
//        코디 후보는 20초마다 자동으로 넘어간다

const $ = (sel) => document.querySelector(sel);
const pad = (n) => String(n).padStart(2, "0");
const esc = (s) =>
	String(s ?? "").replace(
		/[&<>"']/g,
		(c) =>
			({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" })[
				c
			],
	);
const DAYS = ["일", "월", "화", "수", "목", "금", "토"];

const STATE_EVERY_MS = 60_000;
const SENSORS_EVERY_MS = 2_000;
const BRIEFING_EVERY_MS = 30 * 60_000;
const OUTFIT_ROTATE_MS = 20_000;

let state = null;
let candIdx = 0;
let lastSelection = "";
let asleep = false;

// ── 시계 (서버 없이 브라우저에서 1초마다) ──
function tickClock() {
	const n = new Date();
	$("#time").textContent = `${pad(n.getHours())}:${pad(n.getMinutes())}`;
	$("#date").textContent =
		`${n.getMonth() + 1}월 ${n.getDate()}일 ${DAYS[n.getDay()]}요일`;
}

// ── 알림 배너 ──
function renderAlerts() {
	$("#alerts").innerHTML = state.alerts
		.map(
			(a) =>
				`<div class="alert ${esc(a.level)}"><span>${a.icon}</span><span>${esc(a.message)}</span></div>`,
		)
		.join("");
}

// ── 날씨 + 대기질 ──
function renderWeather() {
	const w = state.weather;
	if (!w) {
		$("#weather").innerHTML =
			`<div class="muted">날씨 정보를 불러오지 못했어요</div>`;
		return;
	}
	const hours = w.hourly
		.filter((_, i) => i % 3 === 0)
		.slice(0, 4)
		.map(
			(h) =>
				`<div class="hour"><span>${h.hour}시</span><span>${Math.round(h.temp)}°</span><span class="pop">${h.pop}%</span></div>`,
		)
		.join("");
	const air = state.air ? ` · 초미세먼지 ${esc(state.air.pm25_grade)}` : "";
	$("#weather").innerHTML = `
    <div class="w-main"><span class="w-icon">${w.icon}</span><span class="w-temp">${Math.round(w.temp)}°</span></div>
    <div class="w-sub">${esc(w.city)} · ${esc(w.summary)} · 체감 ${Math.round(w.feels_like)}°</div>
    <div class="w-sub">최저 ${Math.round(w.temp_min)}° / 최고 ${Math.round(w.temp_max)}°${air}</div>
    <div class="hours">${hours}</div>`;
}

// ── 실내 환경 (센서 폴링이 2초마다 갱신) ──
function renderIndoor(i) {
	if (!i || i.temp == null) {
		$("#indoor").innerHTML = `<div class="muted">실내 센서 연결 중…</div>`;
		return;
	}
	$("#indoor").innerHTML = `
    <h3>실내</h3>
    <div class="in-big">${i.temp.toFixed(0)}° · ${Math.round(i.humidity)}%</div>
    <div class="in-sub">습도 ${esc(i.humidity_label)} · 불쾌지수 ${esc(i.discomfort_label)}</div>`;
}

// ── 일정 + 할 일 ──
function renderAgenda() {
	const events = state.events
		.map(
			(e) =>
				`<div class="row"><span class="when">${esc(e.start)}</span><span>${esc(e.title)}</span></div>`,
		)
		.join("");
	const todos = state.todos
		.map(
			(t) =>
				`<div class="row ${t.done ? "done" : ""}"><span class="when">${t.done ? "✓" : "○"}</span><span>${esc(t.text)}</span></div>`,
		)
		.join("");
	const demo = state.events_source === "demo" ? `<small>(DEMO)</small>` : ""; // ICS_URL 을 아직 설정 안 한 경우
	$("#agenda").innerHTML = `
    <h3>오늘 일정${demo}</h3>${events || `<div class="muted">일정이 없어요</div>`}
    <div class="agenda-gap"></div>
    <h3>할 일</h3>${todos || `<div class="muted">할 일이 없어요</div>`}`;
}

// ── 버스 도착 정보 ──
function renderTransit() {
	const t = state.transit,
		box = $("#transit");
	if (!t) {
		box.innerHTML = `<div class="muted">버스 정보를 불러오지 못했어요</div>`;
		return;
	}
	if (t.error) {
		box.innerHTML = `<div class="muted">${esc(t.error)}</div>`;
		return;
	}
	const rows = t.arrivals
		.map((a) => {
			const eta =
				a.min1 == null ? "정보 없음" : a.min1 <= 1 ? "곧 도착" : `${a.min1}분`;
			const soon = a.min1 != null && a.min1 <= 3 ? " soon" : "";
			const left = a.station1 == null ? "" : `${a.station1}정거장`;
			return `<div class="bus"><span class="line">${esc(a.line)}</span><span class="eta${soon}">${eta}</span><span class="left">${left}</span></div>`;
		})
		.join("");
	box.innerHTML = `<h3>🚌 ${esc(t.stop.name)}<small>${esc(t.stop.direction)}</small></h3>${rows || `<div class="muted">도착 예정 버스가 없어요</div>`}`;
}

// ── 코디 (후보를 20초마다 자동으로 넘겨 보여준다) ──
function renderOutfit() {
	const box = $("#outfit"),
		o = state.outfit;
	if (!o) {
		box.innerHTML = `<div class="muted">코디는 날씨 정보가 있어야 계산할 수 있어요</div>`;
		return;
	}
	if (!o.candidates.length) {
		box.innerHTML = `<div class="muted">${esc(o.message)}</div>`;
		return;
	}

	const n = o.candidates.length,
		c = o.candidates[candIdx % n];
	const items = ["top", "bottom", "outer"]
		.filter((k) => c[k])
		.map(
			(k) =>
				`<figure><img src="${c[k].cutout_url}" alt=""><figcaption>${esc(c[k].name)}</figcaption></figure>`,
		)
		.join("");
	const dots = o.candidates
		.map((_, i) => `<i class="${i === candIdx % n ? "on" : ""}"></i>`)
		.join("");
	box.innerHTML = `
    <h3>오늘의 코디<small>체감 ${Math.round(o.feels_like)}°</small></h3>
    <div class="items">${items}</div>
    <ul class="reasons">${c.reasons.map((r) => `<li>${esc(r)}</li>`).join("")}</ul>
    <div class="dots">${dots}</div>`;
	applyTryOn(c);
}

// 현재 코디를 시착 엔진에 알려준다 (바뀐 경우에만)
function applyTryOn(c) {
	const sel = {
		top: c.top?.id ?? null,
		bottom: c.bottom?.id ?? null,
		outer: c.outer?.id ?? null,
	};
	const key = JSON.stringify(sel);
	if (key === lastSelection) return;
	lastSelection = key;
	fetch("/api/tryon/select", {
		method: "POST",
		headers: { "Content-Type": "application/json" },
		body: JSON.stringify(sel),
	}).catch(() => {});
}

// ── 시착 카메라 (켜져 있을 때만 표시) ──
async function checkTryOn() {
	try {
		const s = await (await fetch("/api/tryon/status")).json();
		const box = $("#tryon");
		if (s.available && box.hidden) {
			box.innerHTML = `<img src="/api/tryon/stream" alt="가상 시착">`;
			box.hidden = false;
		}
	} catch {
		/* 서버 연결 실패는 loadState 에서 처리 */
	}
}

// ── 데이터 로드 ──
async function loadState() {
	try {
		state = await (await fetch("/api/state")).json();
		$("#link-status").classList.remove("down");
		renderAlerts();
		renderWeather();
		renderIndoor(state.indoor);
		renderAgenda();
		renderTransit();
		renderOutfit();
	} catch {
		$("#link-status").classList.add("down");
	}
}

// 사람 감지(PIR)와 실내 센서는 자주 확인 (외부 API 를 부르지 않는 가벼운 요청)
async function pollSensors() {
	try {
		const s = await (await fetch("/api/sensors")).json();
		const wasAsleep = asleep;
		asleep = s.presence === false;
		document.body.classList.toggle("asleep", asleep);
		if (wasAsleep && !asleep) loadState(); // 사람이 오면 최신 정보로 갱신
		if (state) renderIndoor(s);
	} catch {
		/* 연결 문제는 loadState 에서 표시 */
	}
}

async function loadBriefing() {
	try {
		const b = await (await fetch("/api/briefing")).json();
		$("#briefing").textContent = b.text;
	} catch {
		/* 이전 문구 유지 */
	}
}

// 코디 후보 자동 넘김 (화면이 꺼진 동안엔 쉰다)
setInterval(() => {
	if (asleep || (state?.outfit?.candidates?.length ?? 0) < 2) return;
	candIdx++;
	renderOutfit();
}, OUTFIT_ROTATE_MS);

tickClock();
setInterval(tickClock, 1000);
loadState().then(() => {
	checkTryOn();
	loadBriefing();
});
setInterval(loadState, STATE_EVERY_MS);
setInterval(pollSensors, SENSORS_EVERY_MS);
setInterval(loadBriefing, BRIEFING_EVERY_MS);
setInterval(checkTryOn, STATE_EVERY_MS);
