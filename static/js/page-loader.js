(function () {
    const loader = document.getElementById("pageLoader");

    if (!loader) return;

    document.querySelectorAll("a[href]").forEach(link => {
        link.addEventListener("click", function (event) {
            const href = this.getAttribute("href");

            if (
                !href ||
                href.startsWith("#") ||
                href.startsWith("javascript:") ||
                this.target === "_blank" ||
                this.hasAttribute("download") ||
                event.ctrlKey ||
                event.metaKey ||
                event.shiftKey ||
                event.altKey
            ) return;

            loader.classList.add("active");
        });
    });

    window.addEventListener("pageshow", function () {
        loader.classList.remove("active");
    });
})();