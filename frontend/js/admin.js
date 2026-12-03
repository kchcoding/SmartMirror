// 폰에서 쓰는 관리 페이지: 옷 등록 / 삭제
const $ = (s) => document.querySelector(s);
const esc = (s) =>
	String(s ?? "").replace(
		/[&<>"']/g,
		(c) =>
			({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" })[
				c
			],
	);
const CAT = { top: "상의", bottom: "하의", outer: "아우터" };

// ── 옷장 ──
async function loadWardrobe() {
	const list = await (await fetch("/api/wardrobe")).json();
	$("#count").textContent = `(${list.length}벌)`;
	$("#wardrobe").innerHTML =
		list
			.map(
				(c) => `
    <div class="card">
      <img src="${c.cutout_url}" alt="">
      <b>${esc(c.name)}</b>
      <span>${CAT[c.category]} · ${esc(c.color)} · 두께 ${c.warmth}${c.waterproof ? " · 방수" : ""}</span>
      <button class="ghost" data-del="${c.id}">삭제</button>
    </div>`,
			)
			.join("") ||
		`<p class="hint">아직 등록한 옷이 없어요. 위에서 첫 옷을 등록해 보세요.</p>`;
}

$("#cloth-form").elements.warmth.addEventListener(
	"input",
	(e) => ($("#warmth-out").textContent = e.target.value),
);

$("#cloth-form").addEventListener("submit", async (e) => {
	e.preventDefault();
	const form = e.target,
		msg = $("#form-msg"),
		btn = form.querySelector("button");
	const fd = new FormData(form);
	fd.set("waterproof", form.elements.waterproof.checked ? "true" : "false");
	btn.disabled = true;
	msg.textContent = "올리는 중… (배경 제거에 몇 초 걸려요)";
	const res = await fetch("/api/wardrobe", { method: "POST", body: fd });
	btn.disabled = false;
	if (res.ok) {
		msg.textContent = "등록했어요!";
		form.reset();
		$("#warmth-out").textContent = "3";
		loadWardrobe();
	} else {
		msg.textContent = (await res.json()).detail || "등록에 실패했어요";
	}
});

$("#wardrobe").addEventListener("click", async (e) => {
	const id = e.target.dataset.del;
	if (id && confirm("이 옷을 삭제할까요?")) {
		await fetch(`/api/wardrobe/${id}`, { method: "DELETE" });
		loadWardrobe();
	}
});

loadWardrobe();
