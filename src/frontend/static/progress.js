for (const list of document.querySelectorAll("[data-events]")) {
    const stream = new EventSource(list.dataset.events);
    stream.addEventListener("progress", (event) => {
        const step = document.createElement("li");
        step.textContent = JSON.parse(event.data).step;
        list.append(step);
    });
    // 서버가 마지막 상태에서 스트림을 닫아요. 브라우저가 다시 연결하지 않게 멈춰요.
    stream.addEventListener("end", () => stream.close());
}

document.querySelector("form[data-confirm]")?.addEventListener("submit", (event) => {
    if (!window.confirm(event.currentTarget.dataset.confirm)) event.preventDefault();
});
